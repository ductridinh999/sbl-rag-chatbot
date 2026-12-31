import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Blank values stop a local .env from being loaded over them, so tests never
# use real keys or settings.
for name in (
    "GROQ_API_KEY", "PINECONE_API_KEY", "JINA_API_KEY", "GOOGLE_API_KEY",
    "ALLOWED_ORIGINS", "DEMO_MODE", "TRUSTED_PROXIES",
):
    os.environ[name] = ""
