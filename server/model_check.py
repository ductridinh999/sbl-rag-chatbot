"""Check that your keys can use the configured models. Makes no paid requests."""
import os

from dotenv import find_dotenv, load_dotenv
from google import genai
from groq import Groq

from rag_engine import DEFAULT_CHAT_MODEL
from scraper import VISION_MODEL

load_dotenv(find_dotenv())


def check(label, key_name, model, lookup):
    if not os.getenv(key_name):
        print(f"{label}: skipped, {key_name} is not set")
        return
    try:
        lookup(model)
        print(f"{label}: OK, {model} is available")
    except Exception as e:
        print(f"{label}: FAILED for {model}: {e}")


check(
    "Chat (Groq)",
    "GROQ_API_KEY",
    os.getenv("CHAT_MODEL") or DEFAULT_CHAT_MODEL,
    lambda model: Groq().models.retrieve(model),
)
check(
    "Images (Gemini)",
    "GOOGLE_API_KEY",
    VISION_MODEL,
    lambda model: genai.Client(api_key=os.environ["GOOGLE_API_KEY"]).models.get(model=model),
)
