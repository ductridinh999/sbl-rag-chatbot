"""Build a new Pinecone index from the article file.

Every run creates a new index and leaves existing ones alone. When it finishes, set
PINECONE_INDEX_NAME to the printed name and restart the server. To undo, set the old
name again. Delete old indexes yourself in the Pinecone console.
"""
import os
import time
from datetime import datetime, timezone

from dotenv import find_dotenv, load_dotenv
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pinecone import Pinecone, ServerlessSpec
from sentence_transformers import SentenceTransformer

from rag_engine import DEFAULT_INDEX_NAME, EMBEDDING_MODEL

KNOWLEDGE_BASE = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "../database/knowledge_base.txt")
)
BATCH_SIZE = 100
COUNT_TIMEOUT_SECONDS = 120


def load_chunks(path):
    """Read the article file and split it. Raises if there is nothing to index."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if not text.strip():
        raise ValueError(f"The article file is empty: {path}")
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150)
    return splitter.split_text(text)


def build_index(pc, embedder, chunks, source, index_name):
    """Create index_name and fill it. Never deletes or changes another index."""
    # Embed first, so that a failure here leaves no half-built index behind
    print(f"Embedding {len(chunks)} chunks...")
    embeddings = embedder.encode(chunks, normalize_embeddings=True).tolist()
    vectors = [
        {
            "id": f"chunk-{i}",
            "values": embedding,
            "metadata": {"text": chunk, "source": source},
        }
        for i, (chunk, embedding) in enumerate(zip(chunks, embeddings))
    ]

    # create_index refuses a name that already exists, and waits until the index is ready
    print(f"Creating new index: {index_name}")
    pc.create_index(
        name=index_name,
        dimension=len(embeddings[0]),
        metric="cosine",
        spec=ServerlessSpec(cloud="aws", region="us-east-1"),
    )

    index = pc.index(name=index_name)
    for start in range(0, len(vectors), BATCH_SIZE):
        index.upsert(vectors=vectors[start : start + BATCH_SIZE], show_progress=False)

    # Pinecone's count lags behind uploads
    deadline = time.monotonic() + COUNT_TIMEOUT_SECONDS
    while True:
        count = index.describe_index_stats().total_vector_count
        if count == len(vectors):
            return
        if time.monotonic() > deadline:
            raise RuntimeError(
                f"{index_name} holds {count} of {len(vectors)} chunks. Don't switch to it."
            )
        time.sleep(2)


def main():
    load_dotenv(find_dotenv())
    if not os.getenv("PINECONE_API_KEY"):
        raise SystemExit("Missing environment variable: PINECONE_API_KEY")

    print(f"Loading articles from: {KNOWLEDGE_BASE}")
    try:
        chunks = load_chunks(KNOWLEDGE_BASE)
    except (OSError, ValueError) as e:
        raise SystemExit(f"Nothing was changed in Pinecone. {e}")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    index_name = f"{DEFAULT_INDEX_NAME}-{stamp}"
    embedder = SentenceTransformer(EMBEDDING_MODEL)
    build_index(Pinecone(), embedder, chunks, KNOWLEDGE_BASE, index_name)

    print(f"\nDone. Uploaded {len(chunks)} chunks to {index_name}.")
    print(f"To use it, set PINECONE_INDEX_NAME={index_name} and restart the server.")


if __name__ == "__main__":
    main()
