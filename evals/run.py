"""Golden evaluation. Calls the pipeline directly, waits between AI calls, and resumes after an interruption.

Run: python -m evals.run   (DATABASE_URL = owner role, plus the AI keys)
A text question counts only after a person has read the filing and put the expected passage in golden.jsonl.
"""
import json
import os
import time
from decimal import Decimal
from pathlib import Path

from tenproof import graph
from tenproof.config import PROMPT_VERSION, settings
from tenproof.llm import LLM
from tenproof.models import AppError
from tenproof.verifier import DOWN, norm, numbers

from . import mutation
from .common import HERE, git_sha, open_owner_db, record

SECONDS_BETWEEN_CALLS = 7            # under 10 calls per minute
# Outside the repository, because the notebook clones it again on each run.
PROGRESS = Path(os.getenv("EVAL_PROGRESS", HERE.parents[1] / "tenproof_eval_progress.json"))


def load_golden():
    return [json.loads(line) for line in (HERE / "golden.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]


def has_value(claims, expected, unit):
    """True if a claim shows the expected value at its own precision, with the right sign or wording."""
    want = Decimal(expected)
    # Percent answers are listed with one decimal, so the last digit may differ by half a step.
    slack = Decimal("0.05") if unit == "percent" else Decimal(0)
    for c in claims:
        for value, tol, kind, _ in numbers(c["text"]):
            if (kind == "percent") != (unit == "percent") or tol > abs(want) / 100:
                continue
            if abs(abs(value) - abs(want)) <= tol + slack and (want > 0 or value < 0 or DOWN.search(c["text"])):
                return True
    return False


def judge(case, out):
    """The verdicts for one question. `draft` is what a visitor would have seen with the verifier off."""
    p, kind = out["payload"], case["kind"]
    if kind in ("fact", "calculation"):
        return {"correct": has_value(p["claims"], case["expected"], case["unit"]),
                "draft_correct": has_value(out.get("first_draft", []), case["expected"], case["unit"])}
    if kind == "refusal":
        reason = (p["refusal"] or {}).get("reason")
        return {"correct": out["status"] == "refused", "draft_correct": not out.get("first_draft"), "reason": reason}
    hit = any(norm(case["expected_passage"]) in norm(t) for t in out.get("retrieved", []))
    return {"correct": hit and out["status"] != "refused", "hit": hit}


def summarise(results, pending):
    def rate(rows, key="correct"):
        return {"passed": sum(bool(r[key]) for r in rows), "total": len(rows)}
    pick = lambda *kinds: [r for r in results if r["kind"] in kinds]
    times = sorted(r["seconds"] for r in results)
    drafted = sum(r["drafted"] for r in results)
    return {
        "values": rate(pick("fact", "calculation")), "values_verifier_off": rate(pick("fact", "calculation"), "draft_correct"),
        "refusals": rate(pick("refusal")), "refusals_verifier_off": rate(pick("refusal"), "draft_correct"),
        "text": rate(pick("text")), "retrieval_hit_at_5": rate(pick("text"), "hit"),
        "text_waiting_for_a_person": pending,
        "claims_dropped": {"passed": sum(r["dropped"] for r in results), "total": drafted},
        "pipeline_seconds": {"median": times[len(times) // 2], "p95": times[min(len(times) - 1, int(len(times) * 0.95))]}
                            if times else None}


def main():
    cfg, golden = settings(), load_golden()
    cases = [c for c in golden if c["kind"] != "text" or c.get("expected_passage")]
    pending = len(golden) - len(cases)
    if pending:
        print(f"{pending} text questions have no expected passage yet. They are reported as waiting, not as passed.")
    with open_owner_db() as db:
        run_key = f"{git_sha()}|{PROMPT_VERSION}|{cfg.gemini_model}|{db.corpus_version()}"
    saved = json.loads(PROGRESS.read_text(encoding="utf-8")) if PROGRESS.exists() else {}
    done = saved.get("results", {}) if saved.get("key") == run_key else {}
    for case in cases:
        if case["id"] in done:
            continue
        llm, start = LLM(cfg, seconds=300, min_interval=SECONDS_BETWEEN_CALLS), time.monotonic()
        try:
            with open_owner_db() as db:
                out = graph.answer(case["question"], db, llm)
        except AppError as e:
            raise SystemExit(f"Stopped at {case['id']}: {e.code}. Progress is saved; run this cell again later.")
        done[case["id"]] = {
            "id": case["id"], "kind": case["kind"], "question": case["question"], "status": out["status"],
            "expected": case.get("expected") or case.get("expected_passage") or case.get("expected_reason"),
            **judge(case, out), "claims": out["payload"]["claims"], "dropped": out["payload"]["dropped"],
            "drafted": len(out.get("first_draft", [])), "evidence": out["payload"]["evidence"],
            "seconds": round(time.monotonic() - start - llm.paced, 2),
            "models": sorted({s["model"] for s in out["trace"] if s.get("model")})}
        PROGRESS.write_text(json.dumps({"key": run_key, "results": done}), encoding="utf-8")
        print("PASS" if done[case["id"]]["correct"] else "FAIL", case["id"], case["question"])
        time.sleep(SECONDS_BETWEEN_CALLS)
    results = [done[c["id"]] for c in cases]
    metrics = summarise(results, pending)
    models = sorted({m for r in results for m in r["models"]})
    with open_owner_db() as db:
        record(db, "golden", ", ".join(models), metrics, results)
    print(json.dumps(metrics, indent=2))
    mutation.main()                  # again, now that golden claims exist


if __name__ == "__main__":
    main()
