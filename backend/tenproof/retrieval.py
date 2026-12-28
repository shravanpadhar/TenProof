"""Finds filing passages: hybrid search when a query vector exists, keyword search when it does not."""
from .config import COMPANIES
from .facts import period_name


def safe_url(url):
    return url if str(url).startswith("https://www.sec.gov/") else None


def search(db, phrases, tickers, years=None, embed=None, keep=5, per_section=3):
    """Best passages over all phrases. Each company is searched alone, so one cannot crowd out another."""
    phrases = [p.strip()[:200] for p in phrases if p.strip()][:3]
    vectors = (embed(phrases) if embed and phrases else None) or [None] * len(phrases)
    best = {}
    for phrase, vector in zip(phrases, vectors):
        for ticker in tickers:
            for row in db.hybrid_search(vector, phrase, [ticker], years, 10):
                if row["id"] not in best or row["score"] > best[row["id"]]["score"]:
                    best[row["id"]] = row
    kept, per = [], {}
    for row in sorted(best.values(), key=lambda r: (-r["score"], r["id"])):
        section = (row["url"], row["section"])
        if per.get(section, 0) < per_section:
            per[section] = per.get(section, 0) + 1
            kept.append(row)
        if len(kept) == keep:
            break
    return kept, any(v is not None for v in vectors)


def chunk_evidence(rows):
    return {f"C{n}": {
        "kind": "chunk", "content": r["content"], "ticker": r["ticker"], "form": r["form"], "section": r["section"],
        "fiscal_year": r["fiscal_year"], "fiscal_period": r["fiscal_period"], "url": safe_url(r["url"]),
        "label": f"{COMPANIES[r['ticker']]['name']} {r['form']}, "
                 f"{period_name(r['fiscal_year'], r['fiscal_period'])}, {r['section']}",
    } for n, r in enumerate(rows, 1)}
