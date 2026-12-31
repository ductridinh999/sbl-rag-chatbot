import os

from dotenv import find_dotenv, load_dotenv
from groq import Groq
from pinecone import Pinecone
from sentence_transformers import SentenceTransformer

load_dotenv(find_dotenv())

EMBEDDING_MODEL = "all-MiniLM-L6-v2"
DEFAULT_INDEX_NAME = "sbl-rag-chatbot"
DEFAULT_CHAT_MODEL = "openai/gpt-oss-120b"
CHUNKS_PER_QUESTION = 4

# Older turns are dropped so a long chat stays inside Groq's free tokens-per-minute limit.
MAX_HISTORY_MESSAGES = 6
MAX_HISTORY_CHARS = 6000

# Both limits include the model's hidden reasoning, not only the visible text.
MAX_ANSWER_TOKENS = 1200
MAX_REWRITE_TOKENS = 500

REWRITE_PROMPT = (
    "Given a chat history and the latest user question "
    "which might reference context in the chat history, "
    "formulate a standalone question which can be understood "
    "without the chat history. Do NOT answer the question, "
    "just reformulate it if needed and otherwise return it as is."
)

ANSWER_PROMPT = (
    "You are a science-based fitness expert. "
    "You have access to a knowledge base of fitness articles (provided below as Context). "
    "Use this Context to answer the user's question directly and naturally. "
    "\n\n"
    "Rules:"
    "\n1. If the user greets you (e.g., 'Hello', 'Hi'), ignore the Context and respond politely, asking how you can help."
    "\n2. Do NOT start your response with 'According to the text' or 'Based on the documents'."
    "\n3. Do NOT mention that you were provided with a text or context. Present the information as your own expert knowledge."
    "\n4. If the Context is not relevant to the question, answer from your general knowledge but mention you are using general knowledge."
    "\n5. Keep the answer under 300 words."
    "\n\n"
    "Context from Knowledge Base:\n"
)


class EmptyAnswerError(RuntimeError):
    """The model finished without writing any visible text."""


def trim_history(history):
    """Keep the most recent turns that fit the limits, starting with a user turn."""
    kept = []
    used = 0
    for msg in reversed(history[-MAX_HISTORY_MESSAGES:]):
        used += len(msg["content"])
        if used > MAX_HISTORY_CHARS:
            break
        kept.append({"role": msg["role"], "content": msg["content"]})
    kept.reverse()
    while kept and kept[0]["role"] != "user":
        kept.pop(0)
    return kept


class SBLRAG:
    def __init__(self):
        missing = [n for n in ("GROQ_API_KEY", "PINECONE_API_KEY") if not os.getenv(n)]
        if missing:
            raise RuntimeError(f"Missing environment variables: {', '.join(missing)}")

        self.model = os.getenv("CHAT_MODEL") or DEFAULT_CHAT_MODEL
        self.llm = Groq(timeout=30.0)
        index_name = os.getenv("PINECONE_INDEX_NAME") or DEFAULT_INDEX_NAME
        self.index = Pinecone().index(name=index_name)
        self.embedder = SentenceTransformer(EMBEDDING_MODEL)

    def _complete(self, system, messages, max_tokens):
        response = self.llm.chat.completions.create(
            model=self.model,
            messages=[{"role": "system", "content": system}, *messages],
            max_completion_tokens=max_tokens,
            temperature=0.3,
            # These two only work on reasoning models such as GPT-OSS.
            reasoning_effort="low",
            include_reasoning=False,
        )
        return (response.choices[0].message.content or "").strip()

    def _retrieve(self, question):
        vector = self.embedder.encode(question, normalize_embeddings=True).tolist()
        result = self.index.query(
            vector=vector, top_k=CHUNKS_PER_QUESTION, include_metadata=True
        )
        return [match.metadata or {} for match in result.matches]

    def ask(self, query, history=()):
        """Return {"answer": str, "sources": [str]}."""
        turns = trim_history(list(history))
        latest = {"role": "user", "content": query}

        search_question = query
        if turns:
            rewritten = self._complete(REWRITE_PROMPT, [*turns, latest], MAX_REWRITE_TOKENS)
            search_question = rewritten or query

        chunks = self._retrieve(search_question)
        context = "\n\n".join(chunk.get("text", "") for chunk in chunks)

        answer = self._complete(ANSWER_PROMPT + context, [*turns, latest], MAX_ANSWER_TOKENS)
        if not answer:
            raise EmptyAnswerError(f"{self.model} returned no visible text")

        sources = sorted({chunk.get("source", "Unknown") for chunk in chunks})
        return {"answer": answer, "sources": sources}
