from types import SimpleNamespace as NS

import numpy as np
import pytest

import rag_engine
from rag_engine import SBLRAG, EmptyAnswerError, trim_history


def make_bot(replies):
    """An SBLRAG with fake services. `sent` records each request to the model."""
    bot = SBLRAG.__new__(SBLRAG)
    sent, searched = [], []

    def create(**kwargs):
        sent.append(kwargs)
        return NS(choices=[NS(message=NS(content=replies.pop(0)))])

    def encode(text, normalize_embeddings):
        searched.append(text)
        return np.array([0.1, 0.2])

    matches = [
        NS(metadata={"text": "Chunk one", "source": "b"}),
        NS(metadata={"text": "Chunk two", "source": "a"}),
    ]
    bot.model = "m"
    bot.llm = NS(chat=NS(completions=NS(create=create)))
    bot.embedder = NS(encode=encode)
    bot.index = NS(query=lambda **kwargs: NS(matches=matches))
    return bot, sent, searched


def test_first_question_uses_one_request_and_the_articles():
    bot, sent, searched = make_bot(["Answer"])
    assert bot.ask("Q") == {"answer": "Answer", "sources": ["a", "b"]}
    assert searched == ["Q"]
    assert len(sent) == 1
    assert "Chunk one" in sent[0]["messages"][0]["content"]


def test_follow_up_searches_with_the_rewritten_question():
    bot, sent, searched = make_bot(["Rewritten", "Answer"])
    bot.ask("And that?", [{"role": "user", "content": "Squats?"}])
    assert searched == ["Rewritten"]
    assert sent[1]["messages"][-1] == {"role": "user", "content": "And that?"}


@pytest.mark.parametrize("reply", ["", None])
def test_empty_answer_is_an_error(reply):
    bot, _, _ = make_bot([reply])
    with pytest.raises(EmptyAnswerError):
        bot.ask("Q")


def test_trim_history_keeps_recent_turns_and_starts_with_user():
    turns = [
        {"role": "user" if i % 2 == 0 else "assistant", "content": str(i)} for i in range(9)
    ]
    assert [t["content"] for t in trim_history(turns)] == ["4", "5", "6", "7", "8"]
    turns[4]["content"] = "x" * rag_engine.MAX_HISTORY_CHARS
    assert [t["content"] for t in trim_history(turns)] == ["6", "7", "8"]
