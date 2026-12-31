import logging
import os
import threading
from typing import Annotated, List, Literal

import groq
import uvicorn
from dotenv import find_dotenv, load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, StringConstraints

from limits import RateLimiter, visitor_address

load_dotenv(find_dotenv())

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("sbl")

DEFAULT_ORIGINS = "https://sbl-rag-chatbot.vercel.app,http://localhost:5173"
ALLOWED_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in (os.getenv("ALLOWED_ORIGINS") or DEFAULT_ORIGINS).split(",")
    if origin.strip()
]
DEMO_MODE = (os.getenv("DEMO_MODE") or "").lower() == "true"
TRUSTED_PROXIES = int(os.getenv("TRUSTED_PROXIES") or 0)

# A follow-up question makes two Groq requests, so 45 questions stay under
# the free plan's 100 requests a day.
limiter = RateLimiter(
    per_minute=int(os.getenv("REQUESTS_PER_MINUTE") or 4),
    per_day=int(os.getenv("QUESTIONS_PER_DAY") or 45),
)

app = FastAPI(title="SBL Chatbot API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

rag_bot = None
rag_lock = threading.Lock()


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: Annotated[str, StringConstraints(max_length=10_000)]


class QueryRequest(BaseModel):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    history: Annotated[List[Message], Field(max_length=50)] = []


class DemoBot:
    """Stands in for the real engine so the site can run without any API keys."""

    def ask(self, query, history=()):
        return {
            "answer": f"**Demo mode, not a real answer.** You asked: {query}",
            "sources": ["demo"],
        }


def get_rag_bot():
    """Load the engine on first use, once, even if several requests arrive together."""
    global rag_bot
    with rag_lock:
        if rag_bot is None and DEMO_MODE:
            logger.warning("DEMO_MODE is on: replies are placeholders, not real answers.")
            rag_bot = DemoBot()
        elif rag_bot is None:
            from rag_engine import SBLRAG

            logger.info("Loading RAG engine for the first time...")
            rag_bot = SBLRAG()
            logger.info("RAG engine loaded.")
        return rag_bot


@app.get("/")
def home():
    return {"status": "online", "message": "Science-Based Lifting Chatbot is Ready"}


@app.post("/chat")
def chat(body: QueryRequest, request: Request):
    visitor = visitor_address(
        request.client.host if request.client else "unknown",
        request.headers.get("x-forwarded-for"),
        TRUSTED_PROXIES,
    )
    refused = limiter.check(visitor)
    if refused == "minute":
        raise HTTPException(429, "You're sending questions too quickly. Please wait a minute.")
    if refused == "day":
        raise HTTPException(429, "The chat has reached today's question limit. Please try again tomorrow.")

    try:
        bot = get_rag_bot()
    except Exception:
        logger.exception("Could not load the RAG engine")
        raise HTTPException(503, "The chat is unavailable right now. Please try again later.")

    try:
        return bot.ask(body.query, history=[msg.model_dump() for msg in body.history])
    except groq.RateLimitError:
        logger.exception("Groq rate limit reached")
        raise HTTPException(503, "The chat is busy or has reached its limit. Please try again later.")
    except Exception:
        logger.exception("Could not answer a question")
        raise HTTPException(500, "Something went wrong while answering. Please try again.")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
