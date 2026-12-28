from fakes import FakeDatabase, chunk
from tenproof.db import HYBRID_SQL
from tenproof.retrieval import chunk_evidence, search


def rows(n, section="Item 7", ticker="AAPL", base=0.05):
    return [chunk(f"{ticker}{section}{i}", ticker, "10-K", 2026, "FY", section, f"text {i}", base - i / 1000)
            for i in range(n)]


def test_sql_placeholders_converted():
    assert "$" not in HYBRID_SQL and "--" not in HYBRID_SQL
    assert all(f"%(p{i})s" in HYBRID_SQL for i in range(1, 6))
    HYBRID_SQL % {f"p{i}": "x" for i in range(1, 6)}          # no stray percent signs


def test_limits_per_section_and_total():
    db = FakeDatabase(chunks=rows(5) + rows(5, "Item 1A", base=0.01))
    got, dense = search(db, ["a", "b"], ["AAPL"])
    assert [r["section"] for r in got] == ["Item 7"] * 3 + ["Item 1A"] * 2 and not dense


def test_each_company_is_searched_alone():
    db = FakeDatabase()
    search(db, ["cloud"], ["MSFT", "NVDA"], [2026])
    assert [s[2] for s in db.searches] == [("MSFT",), ("NVDA",)]


def test_keyword_fallback_and_vectors():
    db = FakeDatabase()
    _, dense = search(db, ["cloud"], ["MSFT"], embed=lambda p: None)
    assert not dense and db.searches[-1][0] is False
    _, dense = search(db, ["cloud"], ["MSFT"], embed=lambda p: [[0.0] * 768])
    assert dense and db.searches[-1][0] is True


def test_only_sec_links():
    bad = {**rows(1)[0], "url": "https://evil.example/x"}
    ev = chunk_evidence([rows(1)[0], bad])
    assert ev["C1"]["url"].startswith("https://www.sec.gov/") and ev["C2"]["url"] is None
