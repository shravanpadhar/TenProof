# TenProof

Ask a question about Apple, Microsoft or NVIDIA filings, and get an answer in which every number is matched to SEC data.

**Live site:** not deployed yet. **Screenshot:** to be added from the live site.

## In 30 seconds

A language model can write a fluent sentence about a 10-K with a wrong number in it. TenProof does not let the model type reported values. The model writes a slot such as `{{F1}}`, code fills in the value, and fixed rules then check the finished sentence for number, company, measure, period and direction. A claim that fails gets one repair. If it fails again, it is removed and counted.

On each answer, **Try to break it** lets you edit a claim and see which rule catches the change. That uses no AI.

## Architecture

```mermaid
flowchart LR
  SEC[SEC EDGAR] -->|Kaggle, by hand| DB[(Neon Postgres + pgvector)]
  UI[Next.js] --> API[FastAPI]
  CLI[CLI and MCP server] --> API
  API --> P[Plan] --> E[Find evidence] --> W[Write] --> V{Check}
  V -->|once| R[Repair] --> V2{Check again} --> S[Drop failures, save, send]
  V --> S
  DB --> E
```

| Evidence | What it is |
|---|---|
| `F` | A value the company reported to the SEC (XBRL) |
| `K` | A calculation done by code from `F` values |
| `C` | Filing text, with a word-for-word quote |

## Results

Not run yet. After the evaluation has run, the numbers are in the `eval_runs` table and on the `/evals` page, including every failure. Copy them here from there, and from nowhere else.

The golden set has 30 questions: 12 facts, 6 calculations, 7 text questions and 5 that must be refused. The error-injection test breaks correct claims on purpose and counts how many the rules catch. Template sentences and AI-written claims are reported separately.

## Known limits

- A claim can cite two years and swap their values. Both values and both years are in the evidence, so the rules let it pass.
- Whether a quote supports a sentence is still judged by an AI model.
- The rules show that a claim matches the filing, not that the filing is right.
- If an answer cites more than one change, the direction words ("rose", "fell") are not checked against the sign.
- An edited claim can match the nine-month input of a calculated quarter. The pipeline does not allow this in its own answers.
- Segment values such as Azure or Data Center revenue come from text only, because SEC's company facts API leaves them out.
- An answer normally takes 2 to 4 AI calls. It takes 5 when the support check itself causes the repair.

## Design choices

- **No text-to-SQL.** The model picks from a fixed list of 15 measures. All SQL is fixed and parameterised.
- **One database.** Text, vectors, values and logs fit in one free Postgres. With about 1,000 passages an exact scan needs no vector index.
- **Fail closed.** If the AI, database or verifier fails, the visitor sees an error or a refusal, never an unchecked claim.
- **Two providers.** Gemini first, Groq as backup. Visitors in the EEA, UK and Switzerland use Groq only, because Google's free tier does not cover them.
- **No agent-to-agent services.** On free functions they would add network calls and failure points and give the visitor nothing.

## Run it

Tests need no keys and no network:

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.txt pytest requests lxml uvicorn "mcp>=2"
.venv/Scripts/python -m pytest -q
```

To work on the website without keys, start the real API on in-memory demo data. Demo passages and most demo values are invented.

```bash
.venv/Scripts/python tests/dev_server.py
cd frontend && npm install && BACKEND_ORIGIN=http://127.0.0.1:8000 npm run dev
```

To deploy: run `notebooks/01_check_keys.md` and `02_ingest.md` on Kaggle, run `db/roles.sql` in Neon, import the repository in Vercel with the variables from `.env.example`, then run `03_evaluate.md`.

### Clients

```bash
python clients/cli.py "What was Apple's revenue in fiscal 2026?"
python clients/mcp_server.py     # stdio MCP server with ask_filings and get_answer
```

Both call the public API and need no keys. `TENPROOF_URL` changes the address. The API is described at `/api/docs`.

## Credit

The idea follows [AtharvaMusale/finsight](https://github.com/AtharvaMusale/finsight). No code, text, tests or questions were copied from it.

Not investment advice. Licence: MIT.
