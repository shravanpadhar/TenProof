import json

from fakes import FACTS, FakeDatabase, FakeLLM, draft
from evals import mutation, run
from tenproof import graph
from test_graph import GOOD, REV


def test_injected_errors_in_templates_are_caught():
    metrics, missed = mutation.inject(mutation.template_claims([dict(f) for f in FACTS]))
    assert metrics["correct_rejected"] == 0 and set(metrics["by_kind"]) == set(mutation.MUTATIONS)
    assert metrics["caught"] == metrics["injected"] > 50, missed


def test_every_metric_wording_passes_and_is_recognised():
    for metric, words in mutation.WORDS.items():
        assert mutation.metrics_in(f"Apple's {words} was") == ({metric} if metric != "cash" else set())


def test_golden_claims_can_be_broken():
    out = graph.answer("q", FakeDatabase(), FakeLLM(plan=REV, compose=draft(GOOD)))
    case = {"claims": out["payload"]["claims"], "evidence": out["payload"]["evidence"]}
    metrics, missed = mutation.inject(mutation.golden_claims({"cases": json.loads(json.dumps([case]))}))
    assert metrics["claims"] == 1 and metrics["injected"] == 5
    assert {m["kind"] for m in missed} <= {"year"}, missed      # a swap to the other cited year is a known limit


def test_golden_file():
    kinds = [c["kind"] for c in run.load_golden()]
    assert {k: kinds.count(k) for k in set(kinds)} == {"fact": 12, "calculation": 6, "text": 7, "refusal": 5}


def test_value_matching():
    c = lambda t: [{"text": t}]
    assert run.has_value(c("Apple's revenue was $478.83 billion."), "478834000000", "USD")
    assert not run.has_value(c("Apple's revenue was $478.93 billion."), "478834000000", "USD")
    assert not run.has_value(c("Apple's revenue was $1 trillion."), "478834000000", "USD")
    assert run.has_value(c("It fell 12.1%."), "-12.1", "percent") and not run.has_value(c("It rose 12.1%."), "-12.1", "percent")
    assert not run.has_value(c("EPS was $2.94."), "2.94", "percent")


def test_summary_counts_waiting_questions_and_verifier_off():
    out = graph.answer("q", FakeDatabase(), FakeLLM(plan=REV, compose=draft(GOOD)))
    case = {"kind": "calculation", "expected": "15.1", "unit": "percent"}
    r = {**case, **run.judge(case, out), "seconds": 1.0, "dropped": 0, "drafted": 1}
    s = run.summarise([r], pending=7)
    assert s["values"] == s["values_verifier_off"] == {"passed": 1, "total": 1} and s["text_waiting_for_a_person"] == 7
    assert s["text"]["total"] == 0
