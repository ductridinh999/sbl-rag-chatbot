# Setup guide

Run the site in demo mode first. It needs no accounts. Then add the accounts one at a time.

Keep every key in the `.env` file only. Never commit it, put it in the website code, or paste it into a chat.

## 1. Run the demo

You need Python 3.12 and Node.js 22. From the repository folder:

```bash
cp .env.example .env
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r server/requirements.txt
cd server && uvicorn main:app --port 8000
```

In a second terminal, from the repository folder:

```bash
cd client && npm ci && npm run dev
```

Open http://localhost:5173 and ask something. The reply should start with "Demo mode".

## 2. Groq: writes the answers

1. Create an account at https://console.groq.com and stay on the free plan.
2. Create a key at https://console.groq.com/keys and set it as `GROQ_API_KEY` in `.env`.
3. Check your limits at https://console.groq.com/settings/limits. If you get fewer than 100 requests a day, lower `QUESTIONS_PER_DAY` to under half of your number, because a follow-up question makes two requests.

## 3. Pinecone: stores the articles

1. Sign in at https://app.pinecone.io, or create an account on the free Starter plan.
2. Create an API key and set it as `PINECONE_API_KEY` in `.env`.
3. Look for an index named `sbl-rag-chatbot`.
   - **It exists and has records:** go to step 5.
   - **It is missing or empty:** do step 4.

## 4. Build the article index, if you need one

Look for `database/knowledge_base.txt` in your old copy of the project. It isn't in the repository.

**If you have it**, put it in `database/`, then run this from `server/`:

```bash
python indexer.py
```

This creates a new index and leaves existing ones alone. Set `PINECONE_INDEX_NAME` in `.env` to the name it prints.

**If you don't have it**, you need two more free keys to collect the articles again:

1. Get a key at https://jina.ai/reader and set it as `JINA_API_KEY`. It reads the article pages.
2. Get a key at https://aistudio.google.com/apikey and set it as `GOOGLE_API_KEY`. It describes the images. On the free tier, Google may use what you send to improve its products.
3. Run `mkdir -p ../database && python scraper.py` from `server/`, check the file it writes, then run `python indexer.py`.

The scraper reads Patreon posts. Make sure you may use them, especially if the chat will be public.

## 5. Turn on real answers

1. In `.env`, set `DEMO_MODE=false`.
2. From `server/`, run `python model_check.py`. The Groq line should say OK. The Gemini line says "skipped" if you have no Google key, which is fine.
3. Restart the server and ask a lifting question. The first one is slow because the server downloads a small language model.

## 6. Put it online

Do this last, once local answers look right.

The server needs about 1 GB of memory or more: loading its libraries alone used about 800 MB in testing. Free hosts with 512 MB, such as Render's free plan, are too small.

On the server's host, set `GROQ_API_KEY`, `PINECONE_API_KEY`, `PINECONE_INDEX_NAME` (if you built a new index), and:

- `ALLOWED_ORIGINS`: your website's address, such as `https://sbl-rag-chatbot.vercel.app`
- `TRUSTED_PROXIES`: usually `1`; check your host's documentation

Leave `DEMO_MODE` unset, and run a single server process, because the limits are counted in memory.

On the website's host, set `VITE_API_URL` to the server's address and redeploy.

## Tests

These need no keys. From `server/`:

```bash
pip install -r requirements-dev.txt
python -m pytest tests
```
