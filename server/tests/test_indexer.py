from types import SimpleNamespace as NS

import numpy as np
import pytest

import indexer


class FakePinecone:
    """Has no delete method, so any attempt to delete an index fails the test."""

    def __init__(self, lose=0):
        self.created = []
        self.vectors = []
        self.lose = lose

    def create_index(self, name, **kwargs):
        self.created.append((name, kwargs["dimension"]))

    def index(self, name):
        return NS(
            upsert=lambda vectors, show_progress: self.vectors.extend(vectors),
            describe_index_stats=lambda: NS(total_vector_count=len(self.vectors) - self.lose),
        )


embedder = NS(encode=lambda chunks, normalize_embeddings: np.ones((len(chunks), 3)))


@pytest.mark.parametrize("content", [None, "  \n"])
def test_bad_input_never_reaches_pinecone(tmp_path, monkeypatch, content):
    path = tmp_path / "kb.txt"
    if content is not None:
        path.write_text(content)
    monkeypatch.setattr(indexer, "KNOWLEDGE_BASE", str(path))
    monkeypatch.setenv("PINECONE_API_KEY", "x")

    def fail(*args, **kwargs):
        raise AssertionError("contacted Pinecone")

    monkeypatch.setattr(indexer, "Pinecone", fail)
    with pytest.raises(SystemExit, match="Nothing was changed"):
        indexer.main()


def test_builds_a_new_index_with_every_chunk():
    pc = FakePinecone()
    indexer.build_index(pc, embedder, ["c"] * 250, "kb", "new-index")
    assert pc.created == [("new-index", 3)]
    assert len({v["id"] for v in pc.vectors}) == 250
    assert pc.vectors[0]["metadata"] == {"text": "c", "source": "kb"}


def test_incomplete_upload_is_an_error(monkeypatch):
    monkeypatch.setattr(indexer, "COUNT_TIMEOUT_SECONDS", -1)
    with pytest.raises(RuntimeError, match="holds 1 of 2"):
        indexer.build_index(FakePinecone(lose=1), embedder, ["a", "b"], "kb", "new")
