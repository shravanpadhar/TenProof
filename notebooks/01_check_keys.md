# Notebook 01: check the keys

Kaggle, New Notebook. Internet **on**, accelerator **None**. Add the secrets `GEMINI_API_KEY`, `GROQ_API_KEY`, `DATABASE_URL` (owner role) and `SEC_USER_AGENT` under Add-ons, Secrets, and tick each one. Every line must say `OK`.

```python
# Cell A: check keys
!pip -q install "psycopg[binary]"
import os, requests, psycopg
from kaggle_secrets import UserSecretsClient
for k in ["GEMINI_API_KEY", "GROQ_API_KEY", "DATABASE_URL", "SEC_USER_AGENT"]:
    os.environ[k] = UserSecretsClient().get_secret(k).strip()

def show(name, ok, info=""):
    print("OK  " if ok else "FAIL", name, "" if ok else str(info)[:300])

G = "https://generativelanguage.googleapis.com/v1beta/models/"
H = {"x-goog-api-key": os.environ["GEMINI_API_KEY"]}
schema = {"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"]}
r = requests.post(G + "gemini-3.5-flash-lite:generateContent", headers=H, timeout=60, json={
    "contents": [{"parts": [{"text": "Reply with the word ready."}]}],
    "generationConfig": {"responseFormat": {"text": {"mimeType": "application/json", "schema": schema}}}})
show("Gemini text", r.ok, r.text)
r = requests.post(G + "gemini-embedding-2:batchEmbedContents", headers=H, timeout=60, json={"requests": [{
    "model": "models/gemini-embedding-2", "content": {"parts": [{"text": "title: none | text: test"}]},
    "outputDimensionality": 768}]})
show("Gemini embedding (768)", r.ok and len(r.json()["embeddings"][0]["values"]) == 768, r.text)
r = requests.post("https://api.groq.com/openai/v1/chat/completions", timeout=60,
    headers={"Authorization": "Bearer " + os.environ["GROQ_API_KEY"]},
    json={"model": "openai/gpt-oss-120b", "messages": [{"role": "user", "content": "Say ready."}]})
show("Groq", r.ok, r.text)
r = requests.get("https://data.sec.gov/submissions/CIK0000320193.json", timeout=60,
    headers={"User-Agent": os.environ["SEC_USER_AGENT"]})
show("SEC", r.ok, r.status_code)
try:
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        db.execute("CREATE EXTENSION IF NOT EXISTS vector")
    show("Neon + pgvector", True)
except Exception as e:
    show("Neon + pgvector", False, type(e).__name__)
```
