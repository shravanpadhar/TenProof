import json

import pytest
from fastapi.testclient import TestClient

import main
from fakes import FakeDatabase, FakeLLM, draft, make_plan
from test_graph import GOOD, REV

SECRETS = {"DATABASE_URL": "postgres://user:db-secret@host/x", "GEMINI_API_KEY": "gem-secret",
           "GROQ_API_KEY": "groq-secret", "IP_HASH_SECRET": "ip-secret"}


@pytest.fixture
def api(monkeypatch):
    for k, v in SECRETS.items():
        monkeypatch.setenv(k, v)
    db, made = FakeDatabase(), []
    def make_llm(cfg, groq_only=False):
        made.append(FakeLLM(groq_only, plan=REV, compose=draft(GOOD)))
        return made[-1]
    monkeypatch.setattr(main, "connect", db.connect)
    monkeypatch.setattr(main, "make_llm", make_llm)
    client = TestClient(main.app, raise_server_exceptions=False)
    client.db, client.made = db, made
    return client


def ask(api, question="What was Apple's revenue?", **headers):
    r = api.post("/api/ask", json={"question": question}, headers={"x-forwarded-for": "1.2.3.4", **headers})
    assert not any(s in r.text for s in ("db-secret", "gem-secret", "groq-secret", "ip-secret"))
    return [(b.split("\n")[0][7:], json.loads(b.split("data: ", 1)[1])) for b in r.text.split("\n\n") if b.startswith("event")]


def test_stream_order_and_saved_answer(api):
    events = ask(api)
    assert [n for n, _ in events] == ["step"] * 4 + ["answer"]
    assert [d["name"] for n, d in events[:-1]] == ["plan", "find", "write", "check"]
    a = events[-1][1]
    assert a["status"] == "verified" and a["cached"] is False
    saved = api.get(f"/api/answers/{a['id']}").json()
    assert saved["claims"] == a["claims"] and saved["trace"]


def test_cache_hit_costs_nothing(api):
    ask(api)
    counts = dict(api.db.counters)
    events = ask(api, "  what was apple's   REVENUE ")
    assert events[0][0] == "answer" and events[0][1]["cached"] is True
    assert len(api.made) == 1 and api.db.counters == counts


def test_visitor_limit(api):
    for i in range(10):
        assert ask(api, f"Apple revenue question {i}")[-1][0] == "answer"
    name, data = ask(api, "One more question")[-1]
    assert (name, data["code"]) == ("error", "VISITOR_LIMIT") and data["retry_at"].endswith("Z")
    assert ask(api, "Apple revenue question 3")[-1][0] == "answer"               # saved answers still work
    assert ask(api, "Another visitor", **{"x-forwarded-for": "5.6.7.8"})[-1][0] == "answer"


def test_global_limit(api, monkeypatch):
    monkeypatch.setenv("DAILY_QUESTION_CAP", "1")
    ask(api)
    assert ask(api, "Second question")[-1][1]["code"] == "DAILY_LIMIT"
    assert api.db.purged == 1


def test_ip_is_never_stored(api):
    ask(api)
    assert not any("1.2.3.4" in b for b in api.db.counters)


@pytest.mark.parametrize("country,groq_only", [("DE", True), ("GB", True), ("CH", True), ("IN", False), ("", False)])
def test_region_rule(api, country, groq_only):
    ask(api, **{"x-vercel-ip-country": country})
    assert api.made[0].groq_only is groq_only


@pytest.mark.parametrize("q", ["", "ab", "x" * 301, "\u200b\u200b\u200b  "])
def test_bad_questions(api, q):
    assert ask(api, q)[-1][1]["code"] == "INVALID_QUESTION" and not api.made


def test_check_edited_claim(api):
    a = ask(api)[-1][1]
    check = lambda text, i=0: api.post(f"/api/answers/{a['id']}/check", json={"claim_index": i, "text": text})
    text = a["claims"][0]["text"]
    assert check(text).json() == {"passed": True, "issues": []}
    codes = lambda t: {i["code"] for i in check(t).json()["issues"]}
    assert codes(text.replace("478", "487")) == {"NUMBER_NOT_IN_EVIDENCE"}
    assert codes(text.replace("Apple", "Microsoft")) == {"WRONG_COMPANY"}
    assert codes(text.replace("2026", "2024")) == {"WRONG_PERIOD"}
    assert codes(text.replace("rose", "fell")) == {"WRONG_DIRECTION"}
    assert check(text, 5).status_code == 404 and check("x" * 601).status_code == 422
    assert api.get(f"/api/answers/{a['id']}").json()["claims"][0]["text"] == text     # nothing was saved
    assert len(api.made) == 1                                                         # and no AI was used


def test_check_limit(api, monkeypatch):
    a = ask(api)[-1][1]
    monkeypatch.setattr("tenproof.limits.CHECKS_PER_VISITOR", 1)
    codes = [api.post(f"/api/answers/{a['id']}/check", json={"claim_index": 0, "text": "x"}).status_code for _ in range(2)]
    assert codes == [200, 429]


def test_ai_down_and_crash_are_safe(api, monkeypatch):
    monkeypatch.setattr(main, "make_llm", lambda *a, **k: FakeLLM())
    assert ask(api)[-1][1]["code"] == "AI_UNAVAILABLE" and not api.db.answers
    monkeypatch.setattr(main, "make_llm", lambda *a, **k: 1 / 0)
    assert ask(api)[-1][1]["code"] == "SERVER_ERROR"
    def broken(_): raise RuntimeError("password db-secret")
    monkeypatch.setattr(main, "connect", broken)
    r = api.get("/api/examples")
    assert r.status_code == 500 and "db-secret" not in r.text


def test_read_routes(api):
    assert api.get("/api/examples").json() == []
    assert api.get("/api/evals/latest").json() == {"golden": None, "mutation": None}
    assert api.get("/api/corpus").json()["version"] == "demo"
    assert api.get("/api/answers/nope").status_code == 404
    h = api.get("/api/health")
    assert h.json() == {"ok": True, "database": True, "keys": {"gemini": True, "groq": True, "ip_secret": True}}
    assert h.headers["x-content-type-options"] == "nosniff" and "content-security-policy" in h.headers


def test_not_configured(api, monkeypatch):
    monkeypatch.delenv("IP_HASH_SECRET")
    assert ask(api)[-1][1]["code"] == "NOT_CONFIGURED"
    assert api.get("/api/health").status_code == 503
