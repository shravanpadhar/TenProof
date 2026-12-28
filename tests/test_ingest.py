import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "pipeline"))
import ingest as g

PARA = "Demand for example services grew because customers moved more work to the platform. " * 6
HTML = f"""<html><body><div style="display:none"><ix:header xmlns:ix="x">HIDDEN</ix:header></div>
<div>PART I</div><table><tr><td>Item 1.</td><td>Business</td><td>3</td></tr><tr><td>Item 7.</td><td>MD&amp;A</td><td>21</td></tr></table>
<div><span>Item 1.</span><span>&#160;Business</span></div>{''.join(f'<div><span>{i} {PARA}</span></div>' for i in range(9))}
<p>PART II</p><p><b>Item 7. Management\u2019s Discussion</b></p><p>{PARA}</p>
<table><tr><td>Net sales</td><td>$</td><td>478,834</td><td></td><td>15</td><td>%</td></tr></table>
<p>As discussed in Item 1A of this report, risks exist.</p><p>Item 9B. Other</p><p>None</p></body></html>""".encode()

def test_sections_and_chunks():
    lines = g.html_to_lines(HTML)
    assert not any("HIDDEN" in l for l in lines)
    assert "Net sales | $478,834 | 15%" in lines
    s = g.split_sections(lines, "10-K")
    assert set(s) == {"Item 1", "Item 7"}
    assert any("As discussed in Item 1A" in l for l in s["Item 7"])
    chunks = g.chunk_lines(s["Item 1"])
    assert len(chunks) > 1 and all(len(c) <= g.CHUNK_CHARS for c in chunks)
    assert chunks[0].split("\n")[-1].startswith("4 ")            # nothing lost between chunks
    assert {l for c in chunks for l in c.split("\n")} == set(s["Item 1"])

def test_10q_parts_stay_separate():
    lines = ["PART I. Financial Information", "Item 1. Financial Statements", "a" * 300,
             "PART II. Other Information", "Item 1. Legal Proceedings", "b" * 200, "Item 1A. Risk Factors", "c" * 200]
    s = g.split_sections(lines, "10-Q")
    assert set(s) == {"Part I Item 1", "Part II Item 1", "Part II Item 1A"}

def test_fact_labels_ignore_comparatives():
    filings = {"new": {"report_date": "2026-09-26"}, "old": {"report_date": "2025-09-27"}}
    def x(start, end, val, accn, fy, filed): return dict(start=start, end=end, val=val, accn=accn, fy=fy, fp="FY", form="10-K", filed=filed)
    cf = {"facts": {"us-gaap": {"NetIncomeLoss": {"units": {"USD": [
        x("2024-09-29", "2025-09-27", 100, "old", 2025, "2025-10-31"),
        x("2024-09-29", "2025-09-27", 101, "new", 2026, "2026-11-03"),   # restated comparative, tagged fy=2026
        x("2025-09-28", "2026-09-26", 120, "new", 2026, "2026-11-03")]}}}}}
    got = {r[2]: r[5] for r in g.extract_facts("AAPL", cf, filings)}
    assert got == {2025: 101, 2026: 120}
