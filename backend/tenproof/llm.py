"""Gemini first, Groq as backup. Both are called over HTTPS; every reply is validated before use."""
import json
import re
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from pydantic import ValidationError

from .config import REQUEST_SECONDS
from .models import AppError

GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/"
GROQ = "https://api.groq.com/openai/v1/chat/completions"
LIMITS = {"plan": (0, 700), "compose": (0.2, 1200), "support": (0, 500), "repair": (0, 1200)}
CALL_SECONDS, MAX_WAIT = 20, 8
GROQ_REASONING_TOKENS = 500       # gpt-oss counts its reasoning inside the output limit

_used_up = {}                     # provider -> unix time when its daily quota returns (per server instance)


class ProviderError(Exception):
    def __init__(self, kind, wait=None):
        super().__init__(kind)
        self.kind, self.wait = kind, wait     # kind: "minute", "day", "schema" or "error"


def json_schema(model):
    """Pydantic schema with references filled in and only the keywords both providers accept."""
    raw = model.model_json_schema()
    defs = raw.get("$defs", {})

    def walk(node):
        if "$ref" in node:
            return walk(defs[node["$ref"].split("/")[-1]])
        if "anyOf" in node:
            return {"anyOf": [walk(n) for n in node["anyOf"]]}
        out = {k: node[k] for k in ("type", "enum") if k in node}
        if "items" in node:
            out["items"] = walk(node["items"])
        if "properties" in node:
            out["properties"] = {k: walk(v) for k, v in node["properties"].items()}
            out["required"] = list(node["properties"])
            out["additionalProperties"] = False
        return out
    return walk(raw)


def _next_pacific_midnight():
    now = datetime.now(ZoneInfo("America/Los_Angeles"))
    return (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


class LLM:
    def __init__(self, cfg, groq_only=False, client=None, seconds=REQUEST_SECONDS, min_interval=0):
        self.cfg, self.groq_only = cfg, groq_only
        self.http = client or httpx.Client()
        self.deadline = time.monotonic() + seconds
        self.min_interval, self._last, self.paced = min_interval, 0.0, 0.0      # pacing is for evaluation runs

    # ---------- shared ----------
    def time_left(self):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise AppError("TIMEOUT", "This question took too long. Please try again.", status=504)
        return left

    def _pace(self):
        wait = self._last + self.min_interval - time.monotonic()
        if self.min_interval and wait > 0:
            time.sleep(wait)
            self.paced += wait
            self.deadline += wait
        self._last = time.monotonic()

    def _post(self, url, headers, body):
        self._pace()
        try:
            return self.http.post(url, headers=headers, json=body, timeout=min(CALL_SECONDS, self.time_left()))
        except httpx.HTTPError:
            raise ProviderError("error")

    def complete_json(self, system, user, schema, purpose):
        """Returns (validated object, usage)."""
        notes = []
        providers = [("gemini", self.cfg.gemini_key, self._gemini), ("groq", self.cfg.groq_key, self._groq)]
        for name, key, call in providers:
            if not key or (name == "gemini" and self.groq_only):
                continue
            if _used_up.get(name, 0) > time.time():
                notes.append(f"{name}: daily quota used up")
                continue
            waited = bad_json = False
            while True:
                self.time_left()
                try:
                    text, usage = call(system, user, schema, purpose)
                    return schema.model_validate_json(text), {**usage, "provider": name, "notes": notes}
                except ValidationError:
                    notes.append(f"{name}: reply did not match the schema")
                    if bad_json:
                        break
                    bad_json = True
                except ProviderError as e:
                    if e.kind == "minute" and not waited and (e.wait or 0) <= min(MAX_WAIT, self.time_left()):
                        waited = True
                        notes.append(f"{name}: waited for the per-minute limit")
                        time.sleep(e.wait or 1)
                        continue
                    if e.kind == "day":
                        _used_up[name] = time.time() + e.wait
                    notes.append(f"{name}: {'daily quota used up' if e.kind == 'day' else e.kind}")
                    break
        raise AppError("AI_UNAVAILABLE", "Today's free AI quota is used up, or the AI providers are not responding.",
                       status=503)

    # ---------- Gemini ----------
    def _gemini(self, system, user, schema, purpose):
        temperature, max_tokens = LIMITS[purpose]
        r = self._post(f"{GEMINI}{self.cfg.gemini_model}:generateContent", {"x-goog-api-key": self.cfg.gemini_key}, {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens, "responseFormat": {
                "text": {"mimeType": "application/json", "schema": json_schema(schema)}}}})
        self._raise_gemini(r)
        try:
            data = r.json()
            text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"] if not p.get("thought"))
        except (ValueError, KeyError, IndexError):
            text, data = "", {}                    # blocked or empty reply: fails validation
        u = data.get("usageMetadata", {})
        return text, {"model": self.cfg.gemini_model, "input_tokens": u.get("promptTokenCount", 0),
                      "output_tokens": u.get("candidatesTokenCount", 0)}

    def _raise_gemini(self, r):
        if r.status_code == 200:
            return
        if r.status_code == 429:
            if "PerDay" in r.text:
                raise ProviderError("day", _next_pacific_midnight() - time.time())
            m = re.search(r'"retryDelay":\s*"([\d.]+)s"', r.text)
            raise ProviderError("minute", float(m[1]) if m else None)
        raise ProviderError("error")

    # ---------- Groq ----------
    def _groq(self, system, user, schema, purpose):
        try:
            return self._groq_call(system, user, purpose, {"type": "json_schema", "json_schema": {
                "name": purpose, "strict": True, "schema": json_schema(schema)}})
        except ProviderError as e:
            if e.kind != "schema":
                raise
        system += "\n\nReply with JSON only, matching this schema:\n" + json.dumps(json_schema(schema))
        return self._groq_call(system, user, purpose, {"type": "json_object"})

    def _groq_call(self, system, user, purpose, response_format):
        temperature, max_tokens = LIMITS[purpose]
        r = self._post(GROQ, {"Authorization": f"Bearer {self.cfg.groq_key}"}, {
            "model": self.cfg.groq_model, "temperature": temperature, "reasoning_effort": "low",
            "max_completion_tokens": max_tokens + GROQ_REASONING_TOKENS, "response_format": response_format,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        if r.status_code == 400 and response_format["type"] == "json_schema":
            raise ProviderError("schema")
        if r.status_code == 429:
            try:
                wait = float(r.headers.get("retry-after", ""))
            except ValueError:
                wait = None
            if re.search(r"per day|\b[RT]PD\b", r.text):
                raise ProviderError("day", wait or 3600)
            raise ProviderError("minute", wait)
        if r.status_code != 200:
            raise ProviderError("error")
        try:
            data = r.json()
            text = data["choices"][0]["message"]["content"] or ""
        except (ValueError, KeyError, IndexError):
            text, data = "", {}
        u = data.get("usage", {})
        return text, {"model": self.cfg.groq_model, "input_tokens": u.get("prompt_tokens", 0),
                      "output_tokens": u.get("completion_tokens", 0)}

    # ---------- embeddings ----------
    def embed(self, phrases):
        """Query vectors, or None: retrieval then continues with keywords only."""
        if self.groq_only or not self.cfg.gemini_key or _used_up.get("embed", 0) > time.time():
            return None
        model = self.cfg.embed_model
        try:
            r = self._post(f"{GEMINI}{model}:batchEmbedContents", {"x-goog-api-key": self.cfg.gemini_key}, {
                "requests": [{"model": f"models/{model}", "outputDimensionality": 768, "content": {
                    "parts": [{"text": f"task: search result | query: {p}"}]}} for p in phrases]})
            self._raise_gemini(r)
            vectors = [e["values"] for e in r.json()["embeddings"]]
        except ProviderError as e:
            if e.kind == "day":
                _used_up["embed"] = time.time() + e.wait
            return None
        except (ValueError, KeyError):
            return None
        return vectors if len(vectors) == len(phrases) and all(len(v) == 768 for v in vectors) else None
