import json
import time

import httpx
import pytest

from tenproof import llm as L
from tenproof.config import Settings
from tenproof.models import AppError, Draft, Plan, Repair, Support

CFG = Settings("", "gem-secret", "groq-secret", "s", "gem", "oss", "emb", 100)
GOOD = json.dumps({"items": [{"index": 0, "verdict": "yes", "missing": None}]})


def gemini_ok(text=GOOD):
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}],
                                     "usageMetadata": {"promptTokenCount": 7, "candidatesTokenCount": 3}})
def groq_ok(text=GOOD):
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}],
                                     "usage": {"prompt_tokens": 7, "completion_tokens": 3}})
def gemini_429(day):
    quota = "GenerateRequestsPerDayPerProject" if day else "GenerateRequestsPerMinutePerProject"
    return httpx.Response(429, json={"error": {"details": [{"quotaId": quota}, {"retryDelay": "3s"}]}})


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    L._used_up.clear()
    slept = []
    monkeypatch.setattr(L.time, "sleep", slept.append)
    yield slept
    L._used_up.clear()


def make(gemini=(), groq=(), **kw):
    queues, seen = {"gemini": list(gemini), "groq": list(groq)}, []
    def handler(request):
        name = "groq" if "groq" in request.url.host else "gemini"
        seen.append((name, json.loads(request.content)))
        reply = queues[name].pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply
    return L.LLM(CFG, client=httpx.Client(transport=httpx.MockTransport(handler)), **kw), seen


def call(m): return m.complete_json("sys", "user", Support, "support")


def test_gemini_first():
    m, seen = make([gemini_ok()])
    obj, usage = call(m)
    assert obj.items[0].verdict == "yes" and usage["provider"] == "gemini" and usage["input_tokens"] == 7
    fmt = seen[0][1]["generationConfig"]["responseFormat"]["text"]
    assert fmt["mimeType"] == "application/json" and fmt["schema"]["type"] == "object"


def test_daily_limit_switches_and_is_remembered():
    m, seen = make([gemini_429(True)], [groq_ok(), groq_ok()])
    assert call(m)[1]["provider"] == "groq" and call(m)[1]["provider"] == "groq"
    assert [s[0] for s in seen] == ["gemini", "groq", "groq"]
    assert L._used_up["gemini"] > time.time()


def test_minute_limit_waits_once_then_switches(clean):
    m, seen = make([gemini_429(False), gemini_ok()])
    assert call(m)[1]["provider"] == "gemini" and clean == [3.0]
    m, seen = make([gemini_429(False), gemini_429(False)], [groq_ok()])
    assert call(m)[1]["provider"] == "groq"


@pytest.mark.parametrize("failure", [httpx.Response(503), httpx.ReadTimeout("slow"), httpx.Response(404)])
def test_failure_switches_at_once(failure, clean):
    m, seen = make([failure], [groq_ok()])
    assert call(m)[1]["provider"] == "groq" and clean == []


def test_bad_json_retries_once_then_switches():
    m, seen = make([gemini_ok("not json"), gemini_ok()])
    assert call(m)[1]["provider"] == "gemini"
    m, seen = make([gemini_ok("{}"), gemini_ok("{}")], [groq_ok()])
    assert call(m)[1]["provider"] == "groq"


def test_groq_falls_back_to_json_object():
    m, seen = make(groq=[httpx.Response(400), groq_ok()], groq_only=True)
    assert call(m)[0].items
    assert [s[1]["response_format"]["type"] for s in seen] == ["json_schema", "json_object"]


def test_both_down():
    m, _ = make([httpx.Response(500)], [httpx.Response(500)])
    with pytest.raises(AppError) as e: call(m)
    assert e.value.code == "AI_UNAVAILABLE" and "secret" not in e.value.message


def test_region_rule_never_calls_gemini():
    m, seen = make(groq=[groq_ok()], groq_only=True)
    assert m.embed(["x"]) is None
    call(m)
    assert [s[0] for s in seen] == ["groq"]


def test_deadline():
    m, _ = make([gemini_ok()], seconds=-1)
    with pytest.raises(AppError) as e: call(m)
    assert e.value.code == "TIMEOUT"


def test_embedding():
    m, seen = make([httpx.Response(200, json={"embeddings": [{"values": [0.1] * 768}]})])
    assert len(m.embed(["cloud"])[0]) == 768
    body = seen[0][1]["requests"][0]
    assert body["content"]["parts"][0]["text"] == "task: search result | query: cloud" and "task_type" not in body
    m, _ = make([httpx.Response(500)])
    assert m.embed(["cloud"]) is None


@pytest.mark.parametrize("model", [Plan, Draft, Repair, Support])
def test_schemas_are_simple(model):
    text = json.dumps(L.json_schema(model))
    assert not any(w in text for w in ("$ref", "$defs", "default", '"title"'))
