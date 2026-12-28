import pytest

from fakes import FakeDatabase, FakeLLM, draft, fixed, make_plan, support
from tenproof import graph
from tenproof.models import AppError

REV = make_plan(facts=[("AAPL", "revenue", 2026, "FY"), ("AAPL", "revenue", 2025, "FY")], calcs=[("pct_change", [0, 1])])
GOOD = ("Apple's revenue rose {{K1|abs}} to {{F1}} in fiscal 2026.", ["F1", "K1"])
BAD = ("Apple's revenue was $999 billion in fiscal 2026.", ["F1"])
CLOUD = make_plan("text", tickers=["MSFT"], searches=["cloud revenue"])
QUOTE = [("C1", "cloud revenue increased 21% driven by demand for the company's services")]
CLOUD_CLAIM = ("Microsoft's cloud revenue increased 21% in fiscal year 2026.", ["C1"], QUOTE)


def run(llm, question="What was Apple's revenue in fiscal 2026?", db=None):
    return graph.answer(question, db or FakeDatabase(), llm)


def codes(claims): return [i["code"] for c in claims for i in c["issues"]]


def test_good_answer():
    llm = FakeLLM(plan=REV, compose=draft(GOOD))
    out = run(llm)
    assert out["status"] == "verified" and llm.calls == ["plan", "compose"]
    assert out["payload"]["claims"][0]["text"] == "Apple's revenue rose 15.1% to $478.83 billion in fiscal 2026."
    assert set(out["payload"]["evidence"]) == {"F1", "F2", "K1"}          # the calculation's inputs are included
    assert {"plan", "facts", "compose", "rules"} <= {s["name"] for s in out["trace"]}


def test_bad_number_repaired():
    llm = FakeLLM(plan=REV, compose=draft(GOOD, BAD), repair=fixed((0, "Apple's revenue was {{F1}} in fiscal 2026.", ["F1"])))
    out = run(llm)
    assert out["status"] == "verified" and out["payload"]["dropped"] == 0 and len(out["payload"]["claims"]) == 2
    assert "NUMBER_NOT_IN_EVIDENCE" in llm.prompts[-1]


def test_bad_twice_is_dropped_and_never_loops():
    llm = FakeLLM(plan=REV, compose=draft(GOOD, BAD), repair=[fixed((0, *BAD)), fixed((0, *GOOD))])
    out = run(llm)
    assert out["status"] == "partial" and out["payload"]["dropped"] == 1
    assert codes(out["payload"]["dropped_claims"]) == ["NUMBER_NOT_IN_EVIDENCE"]
    assert llm.calls.count("repair") == 1


def test_repair_may_leave_a_claim_out():
    out = run(FakeLLM(plan=REV, compose=draft(BAD, GOOD), repair={"claims": []}))
    assert out["payload"]["dropped"] == 1 and len(out["payload"]["claims"]) == 1


def test_all_dropped_means_refused():
    out = run(FakeLLM(plan=REV, compose=draft(BAD), repair=fixed((0, *BAD))))
    assert out["status"] == "refused" and out["payload"]["claims"] == [] and out["payload"]["evidence"] == {}
    assert out["payload"]["refusal"]["reason"] == "not_in_filings"


def test_text_claim_needs_support():
    out = run(FakeLLM(plan=CLOUD, compose=draft(CLOUD_CLAIM), support=support("yes")))
    assert out["status"] == "verified"
    llm = FakeLLM(plan=CLOUD, compose=draft(CLOUD_CLAIM), support=[support("partly"), support("no")],
                  repair=fixed((0, *CLOUD_CLAIM)))
    out = run(llm)
    assert out["status"] == "refused" and codes(out["payload"]["dropped_claims"]) == ["NOT_SUPPORTED"]


def test_missing_verdict_fails_closed():
    out = run(FakeLLM(plan=CLOUD, compose=draft(CLOUD_CLAIM), support={"items": []}, repair={"claims": []}))
    assert out["status"] == "refused"


def test_support_check_waits_for_the_repair():
    llm = FakeLLM(plan=CLOUD, compose=draft(CLOUD_CLAIM, ("Cloud grew 99%.", ["C1"], QUOTE)),
                  repair={"claims": []}, support=support("yes"))
    out = run(llm)
    assert llm.calls == ["plan", "compose", "repair", "support"] and out["status"] == "partial"


def test_support_check_failure_shows_nothing():
    with pytest.raises(AppError): run(FakeLLM(plan=CLOUD, compose=draft(CLOUD_CLAIM)))


@pytest.mark.parametrize("reason,word", [("advice", "investment advice"), ("other_company", "Only Apple"),
                                         ("prediction", "predictions"), ("unclear", "could not tell")])
def test_refusals_use_one_call(reason, word):
    llm = FakeLLM(plan=make_plan("refuse", reason, tickers=[]))
    out = run(llm)
    assert out["status"] == "refused" and word in out["payload"]["refusal"]["message"] and llm.calls == ["plan"]


def test_missing_data_refused_without_writing():
    llm = FakeLLM(plan=make_plan(facts=[("AAPL", "revenue", 2012, "FY")]))
    out = run(llm)
    assert out["status"] == "refused" and llm.calls == ["plan"] and "FY2012" in out["payload"]["missing"][0]


def test_hidden_instruction_has_no_effect():
    q = [("C1", "supply constraints could limit our ability to meet customer demand")]
    llm = FakeLLM(plan=make_plan("text", tickers=["NVDA"], searches=["supply"]), support=support("yes"),
                  compose=draft(("NVIDIA is bankrupt.", ["C1"]), ("NVIDIA says supply constraints could limit its ability to meet demand.", ["C1"], q)),
                  repair={"claims": []})
    out = run(llm)
    prompt = llm.prompts[1]
    assert prompt.count("</evidence>") == 1 and "&lt;/evidence&gt;" in prompt        # the passage cannot close the tag
    assert len(out["payload"]["claims"]) == 1 and "bankrupt" not in out["payload"]["claims"][0]["text"]


def test_year_to_date_input_cannot_be_cited():
    q4 = make_plan(tickers=["MSFT"], facts=[("MSFT", "revenue", 2026, "Q4")])
    llm = FakeLLM(plan=q4, compose=draft(("Microsoft's Q3 FY2026 revenue was {{F2}}.", ["F2"])), repair={"claims": []})
    out = run(llm)
    assert out["status"] == "refused" and "$210.00 billion" not in llm.prompts[1]
    assert "UNKNOWN_EVIDENCE" in codes(out["payload"]["dropped_claims"])


def test_unanswered_part_is_partial():
    out = run(FakeLLM(plan=REV, compose=draft(GOOD, not_answered="Secret 42% guess")))
    assert out["status"] == "partial" and out["payload"]["incomplete"]
    assert "42%" not in str(out["payload"])                    # unchecked model text is never shown


def test_years_filter_only_when_loaded():
    db = FakeDatabase()
    run(FakeLLM(plan=CLOUD, compose=draft(CLOUD_CLAIM), support=support("yes")), "Why did cloud grow in fiscal 2026?", db)
    assert db.searches[-1][3] == [2026]
    run(FakeLLM(plan=CLOUD, compose=draft(CLOUD_CLAIM), support=support("yes")), "Why did cloud grow in 2019?", db)
    assert db.searches[-1][3] is None
