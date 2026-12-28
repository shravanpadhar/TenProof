"""FastAPI app: routes only. The work happens in the tenproof package."""
import json
import logging
import secrets

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse

from tenproof import db as database, graph, limits
from tenproof.config import GROQ_ONLY_COUNTRIES, PROMPT_VERSION, settings
from tenproof.llm import LLM
from tenproof.models import AppError, AskBody, CheckBody
from tenproof.verifier import check_claim

log = logging.getLogger("tenproof")
app = FastAPI(title="TenProof API", version="1.0", docs_url="/api/docs", redoc_url=None,
              openapi_url="/api/openapi.json")
connect = database.connect                    # tests replace these two
make_llm = LLM

EDGE_CACHE = "public, max-age=0, s-maxage=300, stale-while-revalidate=86400"


# ---------- helpers ----------
def open_db():
    url = settings().database_url
    if not url:
        raise AppError("NOT_CONFIGURED", "The service is not configured yet.", status=503)
    return connect(url)


def visitor(request):
    secret = settings().ip_secret
    if not secret:
        raise AppError("NOT_CONFIGURED", "The service is not configured yet.", status=503)
    # Vercel overwrites this header, so a visitor cannot choose its value there.
    ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client and request.client.host)
    return limits.visitor_id(ip or "unknown", secret)


def safe(error):
    """Any exception becomes a message without internals; the log gets only its type."""
    if isinstance(error, AppError):
        return error
    log.error("unexpected error: %s", type(error).__name__)
    return AppError("SERVER_ERROR", "Something went wrong. Please try again.", status=500)


def cached(body):
    return JSONResponse(body, headers={"Cache-Control": EDGE_CACHE})


def public_answer(row, from_cache=False):
    return {"id": row["id"], "question": row["question"], "status": row["status"], **row["payload"],
            "trace": row["trace"], "created_at": row["created_at"], "cached": from_cache}


@app.exception_handler(Exception)
def on_error(_, error):
    e = safe(error)
    return JSONResponse(e.body(), status_code=e.status)


@app.exception_handler(AppError)
def on_app_error(_, error):
    return JSONResponse(error.body(), status_code=error.status)


@app.exception_handler(RequestValidationError)
def on_bad_body(_, __):
    return JSONResponse({"code": "INVALID_REQUEST", "message": "The request is not valid."}, status_code=422)


@app.middleware("http")
async def headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if request.url.path != "/api/docs":       # the docs page loads its script from a CDN
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    return response


# ---------- routes ----------
def ask_events(raw_question, request):
    question, cfg = limits.clean_question(raw_question), settings()
    who = visitor(request)
    with open_db() as db:
        version = db.corpus_version()
        key = limits.question_key(question, version)
        saved = db.cached_answer(key)
        if saved:                             # saved answers never count against a limit
            yield "answer", public_answer(saved, True)
            return
        limits.count_question(db, who, cfg.daily_cap)
        country = request.headers.get("x-vercel-ip-country", "").upper()
        llm = make_llm(cfg, groq_only=country in GROQ_ONLY_COUNTRIES)
        for kind, value in graph.run(question, db, llm):
            if kind == "step":
                yield kind, value
                continue
            answer_id = secrets.token_urlsafe(9)
            db.save_answer(answer_id, key, question, value["status"], value["payload"], value["trace"])
            log.info("answer %s %s", answer_id, value["status"])
            yield "answer", public_answer(db.answer(answer_id))


@app.post("/api/ask")
def ask(body: AskBody, request: Request):
    """Server-sent events: `step` (progress), then one `answer` or one `error`."""
    def stream():
        yield ": open\n\n"
        try:
            for name, data in ask_events(body.question, request):
                yield f"event: {name}\ndata: {json.dumps(data)}\n\n"
        except Exception as e:                # fail closed: an error, never an unchecked claim
            yield f"event: error\ndata: {json.dumps(safe(e).body())}\n\n"
    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})


def load_answer(db, answer_id):
    row = db.answer(answer_id) if len(answer_id) <= 40 else None
    if not row:
        raise AppError("NOT_FOUND", "This answer does not exist.", status=404)
    return row


@app.get("/api/answers/{answer_id}")
def get_answer(answer_id: str):
    with open_db() as db:
        return cached(public_answer(load_answer(db, answer_id)))


@app.post("/api/answers/{answer_id}/check")
def check(answer_id: str, body: CheckBody, request: Request):
    """Runs the fixed rules on an edited claim. No AI call, and nothing is saved."""
    who = visitor(request)
    with open_db() as db:
        limits.count_check(db, who)
        payload = load_answer(db, answer_id)["payload"]
    if body.claim_index >= len(payload["claims"]):
        raise AppError("NOT_FOUND", "This claim does not exist.", status=404)
    claim = {**payload["claims"][body.claim_index], "text": body.text}
    issues = check_claim(claim, payload["evidence"])
    return {"passed": not issues, "issues": issues}


@app.get("/api/examples")
def examples():
    with open_db() as db:
        return cached(db.examples())


@app.get("/api/evals/latest")
def evals():
    out = {}
    with open_db() as db:
        for kind in ("golden", "mutation"):
            run = db.latest_eval(kind)
            if run:                           # evidence is stored for re-use, but too large to send
                run["cases"] = [{k: v for k, v in c.items() if k not in ("evidence", "retrieved")}
                                for c in run["cases"]]
            out[kind] = run
    return cached(out)


@app.get("/api/corpus")
def corpus():
    with open_db() as db:
        return cached({"version": db.corpus_version(), "prompt_version": PROMPT_VERSION, "filings": db.filings(),
                       "periods": db.fact_periods()})


@app.get("/api/health")
def health():
    cfg = settings()
    try:
        with open_db() as db:
            reachable = db.ping()
    except Exception:
        reachable = False
    keys = {"gemini": bool(cfg.gemini_key), "groq": bool(cfg.groq_key), "ip_secret": bool(cfg.ip_secret)}
    ok = reachable and keys["ip_secret"] and (keys["gemini"] or keys["groq"])
    return JSONResponse({"ok": ok, "database": reachable, "keys": keys}, status_code=200 if ok else 503)
