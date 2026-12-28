import random, re, sys, pathlib
from decimal import Decimal
import pytest
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "backend"))
from tenproof import calc
from tenproof.verifier import check_claim, metrics_in, numbers, render

# Values reported by the companies to the SEC (XBRL companyfacts).
def F(t, metric, v, y, p="FY", unit="USD"):
    return {"kind": "fact", "metric": metric, "value": Decimal(str(v)), "unit": unit, "ticker": t, "fiscal_year": y, "fiscal_period": p}

EV = {"F1": F("AAPL", "revenue", 478834000000, 2026), "F2": F("AAPL", "revenue", 416161000000, 2025),
      "F3": F("NVDA", "gross_profit", 15360000000, 2023), "F4": F("NVDA", "gross_profit", 17480000000, 2022), "F5": F("NVDA", "eps_diluted", "2.70", 2027, "Q3", "USD/shares"),
      "C1": {"kind": "chunk", "ticker": "MSFT", "fiscal_year": 2026, "fiscal_period": "FY",
             "content": "Example passage: cloud revenue increased 21% driven by demand for the company\u2019s services in fiscal year 2026."}}
def K(op, *ids):
    v, u = calc.run(op, [EV[i] for i in ids]); return {"kind": "calc", "value": v, "unit": u, "op": op, "inputs": list(ids)}
EV["K1"] = K("pct_change", "F1", "F2"); EV["K2"] = K("pct_change", "F3", "F4")

def claim(text, ev=(), quotes=()):
    return {"text": render(text, EV), "evidence": list(ev), "quotes": [{"chunk": c, "text": t} for c, t in quotes]}
def codes(c): return {i["code"] for i in check_claim(c, EV)}

QUOTE = [("C1", "cloud revenue increased 21% driven by demand for the company's services")]
GOOD = [claim("Apple's revenue rose {{K1|abs}} to {{F1}} in fiscal 2026, from {{F2}} in fiscal 2025.", ["F1", "F2", "K1"]),
        claim("NVIDIA's gross profit fell {{K2|abs}} in FY2023.", ["K2"]),
        claim("NVIDIA earned {{F5}} per diluted share in Q3 FY2027.", ["F5"]),
        claim("Microsoft's cloud revenue increased 21% in fiscal year 2026.", ["C1"], QUOTE)]

@pytest.mark.parametrize("c", GOOD)
def test_good_claims_pass(c): assert check_claim(c, EV) == [], c["text"]

def test_render(): assert GOOD[0]["text"].startswith("Apple's revenue rose 15.1% to $478.83 billion in fiscal 2026, from $416.16 billion")
def test_rounding():
    assert not codes(claim("Apple's revenue was $478.8 billion.", ["F1"]))
    assert not codes(claim("Apple's revenue was $479 billion.", ["F1"]))
    assert codes(claim("Apple's revenue was $478.9 billion.", ["F1"])) == {"NUMBER_NOT_IN_EVIDENCE"}

@pytest.mark.parametrize("c,code", [
    (claim("Apple's revenue was $487.83 billion.", ["F1"]), "NUMBER_NOT_IN_EVIDENCE"),
    (claim("Apple's revenue was $478.83 million.", ["F1"]), "NUMBER_NOT_IN_EVIDENCE"),
    (claim("Microsoft's revenue was {{F1}}.", ["F1"]), "WRONG_COMPANY"),
    (claim("Apple's revenue was {{F1}} in 2024.", ["F1"]), "WRONG_PERIOD"),
    (claim("NVIDIA earned {{F5}} per share in Q2 FY2027.", ["F5"]), "WRONG_PERIOD"),
    (claim("NVIDIA's gross profit rose {{K2|abs}}.", ["K2"]), "WRONG_DIRECTION"),
    (claim("Apple's net income was {{F1}}.", ["F1"]), "WRONG_METRIC"),
    (claim("Apple is large."), "NO_EVIDENCE"), (claim("Apple earned {{F9}}.", ["F9"]), "UNFILLED_SLOT"),
    (claim("Cloud grew 21%.", ["C1"], [("C1", "cloud revenue increased 21% because of price rises")]), "QUOTE_NOT_FOUND"),
    (claim("Cloud grew.", ["C1"]), "MISSING_QUOTE"),
    (claim("Cloud grew 12%.", ["C1"], QUOTE), "NUMBER_NOT_IN_EVIDENCE")])
def test_bad_claims_fail(c, code): assert code in codes(c)

def test_number_parsing():
    assert numbers("In Q3 FY2027 (Form 10-Q, Item 1A, June 30, 2026) and 2025") == []
    assert [n[0] for n in numbers("$1,234.5 million and (3.2)% and $2,025 million")] == [Decimal("1234500000"), Decimal("-3.2"), Decimal("2025000000")]
def test_cost_of_revenue_is_not_revenue():
    assert metrics_in("cost of revenue and gross margin") == {"cost_of_revenue", "gross_profit"}
def test_calc_refuses():
    with pytest.raises(calc.CalcError): calc.run("pct_change", [EV["F1"], EV["F5"]])
    with pytest.raises(calc.CalcError): calc.run("eval", [EV["F1"], EV["F2"]])
