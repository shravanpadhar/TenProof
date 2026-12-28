import pathlib

import pytest

from fakes import FakeDatabase
from tenproof import facts
from tenproof.models import CalcRequest, FactRequest


def ask(*requests, calcs=()):
    return facts.gather(FakeDatabase(), [FactRequest(ticker=t, metric=m, fiscal_year=y, fiscal_period=p)
                                         for t, m, y, p in requests], [CalcRequest(op=o, args=a) for o, a in calcs])


def test_reported_value():
    ev, visible, missing = ask(("AAPL", "revenue", 2026, "FY"))
    assert visible == ["F1"] and not missing
    assert ev["F1"]["value"] == "478834000000" and ev["F1"]["display"] == "$478.83 billion"
    assert ev["F1"]["url"].startswith("https://www.sec.gov/Archives/edgar/data/320193/")


def test_q4_is_derived_and_labelled():
    ev, visible, _ = ask(("MSFT", "revenue", 2026, "Q4"))
    assert visible == ["K1"] and set(ev) == {"F1", "F2", "K1"}
    k = ev["K1"]
    assert (k["value"], k["op"], k["note"]) == ("90000000000", "difference", "calculated, not reported")
    assert "nine months" in ev["F2"]["label"]


@pytest.mark.parametrize("period,value", [("Q1", "20000000000"), ("Q2", "30000000000"), ("Q3", "35000000000"),
                                          ("Q4", "40000000000")])
def test_cash_flow_quarters(period, value):
    ev, visible, _ = ask(("MSFT", "capex", 2026, period))
    assert ev[visible[0]]["value"] == value


def test_q4_eps_refused():
    ev, visible, missing = ask(("AAPL", "eps_diluted", 2026, "Q4"))
    assert not visible and "EPS cannot be calculated" in missing[0]


def test_missing_value_is_reported_not_replaced():
    ev, visible, missing = ask(("AAPL", "revenue", 2012, "FY"), ("AAPL", "net_income", 2026, "FY"))
    assert not ev and not visible
    assert missing[0] == "Apple revenue, FY2012: not reported in the loaded data." and len(missing) == 2


def test_different_tags_are_not_subtracted():
    _, visible, missing = ask(("NVDA", "revenue", 2026, "Q4"))
    assert not visible and "different SEC tags" in missing[0]


def test_latest():
    ev, _, _ = ask(("MSFT", "revenue", None, None), ("MSFT", "revenue", None, "FY"), ("MSFT", "revenue", None, "Q4"),
                   ("MSFT", "revenue", 2027, None))
    assert [ev[i]["label"] for i in ("F1", "F2", "K1")] == [
        "Microsoft revenue, Q1 FY2027", "Microsoft revenue, FY2026", "Microsoft revenue, Q4 FY2026"]


def test_balance_sheet_at_year_end():
    ev, visible, _ = ask(("AAPL", "inventory", 2026, "Q4"))
    assert ev[visible[0]]["fiscal_period"] == "FY"


def test_calculations():
    rev = [("AAPL", "revenue", 2025, "FY"), ("AAPL", "revenue", 2026, "FY")]
    ev, visible, _ = ask(*rev, calcs=[("pct_change", [0, 1])])            # wrong order given: still new vs old
    assert ev[visible[-1]]["display"] == "15.1%" and ev[visible[-1]]["inputs"] == ["F2", "F1"]
    ev, visible, _ = ask(("NVDA", "gross_profit", 2026, "FY"), ("NVDA", "revenue", 2026, "FY"), calcs=[("share_pct", [0, 1])])
    assert ev[visible[-1]]["display"] == "70.0%"
    ev, visible, _ = ask(("MSFT", "revenue", 2026, "Q4"), ("MSFT", "revenue", 2027, "Q1"), calcs=[("pct_change", [1, 0])])
    assert ev[visible[-1]]["display"] == "-5.6%"                          # a derived quarter may be an input


@pytest.mark.parametrize("requests,calc", [
    ([("AAPL", "revenue", 2026, "FY"), ("MSFT", "revenue", 2026, "FY")], ("pct_change", [0, 1])),
    ([("MSFT", "revenue", 2026, "FY"), ("MSFT", "revenue", 2027, "Q1")], ("pct_change", [1, 0])),
    ([("AAPL", "net_income", 2025, "FY"), ("AAPL", "revenue", 2026, "FY")], ("share_pct", [0, 1])),
    ([("AAPL", "revenue", 2026, "FY")], ("difference", [0, 0])),
    ([("AAPL", "net_income", 2025, "FY"), ("AAPL", "revenue", 2026, "FY")], ("difference", [0, 1]))])
def test_mismatched_calculations_are_skipped(requests, calc):
    _, visible, missing = ask(*requests, calcs=[calc])
    assert not any(v.startswith("K") for v in visible) and "skipped" in missing[0]


def test_calc_with_missing_or_unknown_input():
    _, visible, missing = ask(("AAPL", "revenue", 2026, "FY"), ("AAPL", "revenue", 2020, "FY"),
                              calcs=[("pct_change", [0, 1]), ("pct_change", [0, 7])])
    assert visible == ["F1"] and len(missing) == 1


def test_every_metric_is_ingested():
    import ingest
    from tenproof.config import METRICS
    from tenproof.models import Metric
    assert set(METRICS) == set(ingest.METRICS) == set(Metric.__args__)
    assert {k: v[1] for k, v in METRICS.items()} == {k: v[2] for k, v in ingest.METRICS.items()}


def test_sql_copies_match():
    root = pathlib.Path(__file__).parents[1]
    assert (root / "db/hybrid_search.sql").read_text() == (root / "backend/tenproof/hybrid_search.sql").read_text()
