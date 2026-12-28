"""TenProof ingestion. Run on Kaggle (CPU, internet on), never on Vercel.

Environment: SEC_USER_AGENT ("Your Name you@example.com"), DATABASE_URL (owner role), GEMINI_API_KEY
Safe to re-run: finished chunks are skipped, so a used-up daily quota only means "run it again tomorrow".
"""
import hashlib, os, re, sys, time
from datetime import date

import requests
from lxml import html as LH

COMPANIES = {"AAPL": "0000320193", "MSFT": "0000789019", "NVDA": "0001045810"}
FIRST_FISCAL_YEAR = 2022          # facts older than this are ignored
TENKS, TENQS = 1, 3               # filings per company that get text chunks
EMBED_MODEL = os.getenv("EMBED_MODEL", "gemini-embedding-2")
EMBED_CAP = int(os.getenv("EMBED_CAP", "800"))   # per run; leaves daily quota for live questions
CHUNK_CHARS, OVERLAP_CHARS = 2800, 300

# metric -> (us-gaap tags in order of preference, unit, "flow" or "instant")
METRICS = {
    "revenue": (["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues"], "USD", "flow"),
    "cost_of_revenue": (["CostOfRevenue", "CostOfGoodsAndServicesSold"], "USD", "flow"),
    "gross_profit": (["GrossProfit"], "USD", "flow"),
    "operating_income": (["OperatingIncomeLoss"], "USD", "flow"),
    "net_income": (["NetIncomeLoss"], "USD", "flow"),
    "rnd_expense": (["ResearchAndDevelopmentExpense"], "USD", "flow"),
    "eps_diluted": (["EarningsPerShareDiluted"], "USD/shares", "flow"),
    "operating_cash_flow": (["NetCashProvidedByUsedInOperatingActivities"], "USD", "flow"),
    "capex": (["PaymentsToAcquirePropertyPlantAndEquipment",
               "PaymentsToAcquireProductiveAssets"], "USD", "flow"),
    "share_repurchases": (["PaymentsForRepurchaseOfCommonStock"], "USD", "flow"),
    "total_assets": (["Assets"], "USD", "instant"),
    "total_liabilities": (["Liabilities"], "USD", "instant"),
    "shareholders_equity": (["StockholdersEquity"], "USD", "instant"),
    "cash": (["CashAndCashEquivalentsAtCarryingValue"], "USD", "instant"),
    "inventory": (["InventoryNet"], "USD", "instant"),
}
# NVIDIA split 10-for-1 in June 2024. Per-share values last filed before then are on the old basis.
SPLIT_BASIS_FROM = {"NVDA": "2024-06-10"}

KEEP_SECTIONS = {
    "10-K": {"Item 1", "Item 1A", "Item 3", "Item 7", "Item 7A", "Item 8"},
    "10-Q": {"Part I Item 1", "Part I Item 2", "Part I Item 3", "Part II Item 1", "Part II Item 1A"},
}


# ---------- SEC ----------
def sec_get(url):
    for attempt in range(4):
        r = requests.get(url, headers={"User-Agent": os.environ["SEC_USER_AGENT"]}, timeout=60)
        time.sleep(0.25)          # about 4 requests/second; SEC allows 10
        if r.status_code == 200:
            return r
        if r.status_code == 403:
            sys.exit("SEC returned 403: set SEC_USER_AGENT to 'Your Name you@example.com'.")
        time.sleep(5 * (attempt + 1))
    r.raise_for_status()


def list_filings(submissions):
    """Original 10-K and 10-Q filings, newest first, keyed by accession number."""
    r, cik, out = submissions["filings"]["recent"], int(submissions["cik"]), {}
    for form, end, filed, acc, doc in zip(r["form"], r["reportDate"], r["filingDate"],
                                          r["accessionNumber"], r["primaryDocument"]):
        if form in ("10-K", "10-Q"):
            out[acc] = {"form": form, "report_date": end, "filed_date": filed,
                        "url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}"}
    return out


# ---------- XBRL facts ----------
def period_labels(companyfacts, filings):
    """report date -> (fiscal year, fiscal period).

    The fy/fp fields describe the FILING, not the number. A 10-K for FY2026 also repeats FY2025 and
    FY2024 values, all tagged fy=2026. So a label is trusted only when the fact ends on that filing's
    own report date.
    """
    labels = {}
    for tag in companyfacts["facts"]["us-gaap"].values():
        for rows in tag["units"].values():
            for x in rows:
                f = filings.get(x["accn"])
                if f and x["end"] == f["report_date"] and x.get("fy") and x.get("fp"):
                    labels[x["end"]] = (x["fy"], x["fp"])
    return labels


def classify_span(start, end):
    if not start:
        return "INSTANT"
    days = (date.fromisoformat(end) - date.fromisoformat(start)).days
    if 80 <= days <= 100:
        return "Q"
    if 170 <= days <= 285:
        return "YTD"
    if 350 <= days <= 380:
        return "FY"
    return None


def extract_facts(ticker, companyfacts, filings):
    labels, best = period_labels(companyfacts, filings), {}
    gaap = companyfacts["facts"]["us-gaap"]
    for metric, (tags, unit, kind) in METRICS.items():
        for rank, tag in enumerate(tags):
            for x in gaap.get(tag, {}).get("units", {}).get(unit, []):
                if x["form"] not in ("10-K", "10-Q") or x["end"] not in labels:
                    continue
                fy, fp = labels[x["end"]]
                span = classify_span(x.get("start"), x["end"])
                if fy < FIRST_FISCAL_YEAR or span is None or (span == "INSTANT") != (kind == "instant"):
                    continue
                if (span == "FY") != (fp == "FY") and span != "INSTANT":
                    continue      # e.g. a stand-alone Q4 inside a 10-K
                if span == "YTD" and fp == "Q1":
                    continue
                if unit != "USD" and x["filed"] < SPLIT_BASIS_FROM.get(ticker, ""):
                    continue
                key = (metric, fy, fp, span)
                # Prefer the first tag, then the newest filing (it carries restated values).
                order = (-rank, x["filed"])
                if key not in best or order > best[key][0]:
                    best[key] = (order, (ticker, metric, fy, fp, span, x["val"], unit,
                                         x.get("start"), x["end"], tag, x["accn"], x["filed"]))
    return [row for _, row in best.values()]


# ---------- filing text ----------
BLOCKS = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table"}
PART = re.compile(r"^part\s+(i{1,3}|iv)\b[.\s]*", re.I)
ITEM = re.compile(r"^item\s+(\d{1,2}[abc]?)\s*[.:\-\u2013\u2014|]", re.I)


def clean(s):
    return re.sub(r"\s+", " ", s.replace("\u00a0", " ").replace("\u200b", "")).strip()


def html_to_lines(raw):
    root = LH.fromstring(raw)
    for el in root.xpath("//*[name()='ix:header' or name()='script' or name()='style']"):
        el.drop_tree()
    lines = []

    def walk(el):
        if not isinstance(el.tag, str):
            return
        if el.tag == "table":
            for tr in el.iter("tr"):
                cells = [clean(td.text_content()) for td in tr.iter("td", "th")]
                row = " | ".join(c for c in cells if c)
                row = re.sub(r"([$(]) \| ", r"\1", row)           # "$ | 5" -> "$5"
                row = re.sub(r" \| (\)%?|%)", r"\1", row)         # "5 | %" -> "5%"
                if row:
                    lines.append(row)
        elif any(isinstance(c.tag, str) and c.tag in BLOCKS for c in el.iterdescendants()):
            if clean(el.text or ""):
                lines.append(clean(el.text))
            for child in el:
                walk(child)
                if clean(child.tail or ""):
                    lines.append(clean(child.tail))
        else:
            t = clean(el.text_content())
            if t:
                lines.append(t)

    walk(root)
    return lines


def split_sections(lines, form):
    """The table of contents repeats every heading, so keep the longest body for each section."""
    found, part, name, body = {}, "Part I", None, []

    def flush():
        if name and len(" ".join(body)) > len(" ".join(found.get(name, []))):
            found[name] = list(body)

    for line in lines:
        rest, p = line, PART.match(line)
        if p and len(line) < 200:
            part = "Part " + p.group(1).upper()
            rest = line[p.end():].lstrip(" -|,\u2013\u2014")
        m = ITEM.match(rest)
        if m and len(line) < 200:
            flush()
            item = "Item " + m.group(1).upper()
            name, body = (item if form == "10-K" else f"{part} {item}"), []
        elif name:
            body.append(line)
    flush()
    return {k: v for k, v in found.items() if k in KEEP_SECTIONS[form]}


def chunk_lines(lines):
    pieces = []
    for line in lines:                                   # a very long paragraph is split at sentences
        while len(line) > CHUNK_CHARS:
            cut = line.rfind(". ", 0, CHUNK_CHARS)
            cut = cut + 1 if cut > CHUNK_CHARS // 2 else CHUNK_CHARS
            pieces.append(line[:cut].strip())
            line = line[cut:].strip()
        if line:
            pieces.append(line)
    chunks, cur = [], []
    for p in pieces:
        if cur and sum(len(x) + 1 for x in cur) + len(p) > CHUNK_CHARS:
            chunks.append("\n".join(cur))
            tail = []
            while cur and sum(len(x) for x in tail) + len(cur[-1]) <= OVERLAP_CHARS:
                tail.insert(0, cur.pop())
            cur = tail if sum(len(x) + 1 for x in tail) + len(p) <= CHUNK_CHARS else []
        cur.append(p)
    if cur:
        chunks.append("\n".join(cur))
    return [c for c in chunks if len(c) > 150]


def chunk_id(accession, section, position, content):
    return hashlib.sha256(f"{accession}|{section}|{position}|{content}".encode()).hexdigest()[:24]


# ---------- embeddings ----------
def embed_documents(items):
    """items: [(title, text)] -> list of 768-dim vectors."""
    body = {"requests": [{"model": f"models/{EMBED_MODEL}",
                          "content": {"parts": [{"text": f"title: {t} | text: {x}"}]},
                          "outputDimensionality": 768} for t, x in items]}
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{EMBED_MODEL}:batchEmbedContents"
    for attempt in range(5):
        r = requests.post(url, json=body, timeout=120, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
        if r.status_code == 200:
            return [e["values"] for e in r.json()["embeddings"]]
        if r.status_code == 429 and "PerDay" in r.text:
            return None
        if r.status_code not in (429, 500, 502, 503, 504):
            sys.exit(f"Embedding failed: HTTP {r.status_code}: {r.text[:300]}")
        time.sleep(20 * (attempt + 1))
    return None


# ---------- main ----------
def main():
    import psycopg
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        for ticker, cik in COMPANIES.items():
            filings = list_filings(sec_get(f"https://data.sec.gov/submissions/CIK{cik}.json").json())
            cf = sec_get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json").json()
            labels = period_labels(cf, filings)
            facts = extract_facts(ticker, cf, filings)
            db.execute("DELETE FROM facts WHERE ticker = %s", (ticker,))
            with db.cursor() as cur:
                cur.executemany("INSERT INTO facts VALUES (" + ",".join(["%s"] * 12) + ")", facts)
            wanted = [(a, f) for a, f in filings.items() if f["form"] == "10-K"][:TENKS] + \
                     [(a, f) for a, f in filings.items() if f["form"] == "10-Q"][:TENQS]
            for acc, f in wanted:
                if f["report_date"] not in labels:
                    print("  skipped, no fiscal label yet:", acc)
                    continue
                fy, fp = labels[f["report_date"]]
                db.execute("""INSERT INTO filings VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                              ON CONFLICT (accession) DO NOTHING""",
                           (acc, ticker, f["form"], fy, fp, f["report_date"], f["filed_date"], f["url"]))
                sections = split_sections(html_to_lines(sec_get(f["url"]).content), f["form"])
                missing = KEEP_SECTIONS[f["form"]] - set(sections)
                ids = []
                for section, lines in sections.items():
                    for i, text in enumerate(chunk_lines(lines)):
                        ids.append(chunk_id(acc, section, i, text))
                        db.execute("""INSERT INTO chunks (id, accession, section, position, content)
                                      VALUES (%s,%s,%s,%s,%s) ON CONFLICT (id) DO NOTHING""",
                                   (ids[-1], acc, section, i, text))
                # Drop chunks left over from an older version of the chunker.
                db.execute("DELETE FROM chunks WHERE accession = %s AND NOT (id = ANY(%s))", (acc, ids))
                print(f"  {ticker} {f['form']} FY{fy} {fp}: {len(ids)} chunks"
                      + (f"  MISSING {sorted(missing)}" if missing else ""))
            # Keep only the newest filings, so the corpus does not grow without limit.
            db.execute("DELETE FROM filings WHERE ticker = %s AND NOT (accession = ANY(%s))",
                       (ticker, [a for a, _ in wanted]))
            db.commit()
            print(f"{ticker}: {len(facts)} facts")

        todo = db.execute("""SELECT c.id, f.ticker||' '||f.form||' FY'||f.fiscal_year||' '||f.fiscal_period||' '||c.section,
                                    c.content FROM chunks c JOIN filings f USING (accession)
                             WHERE c.embedding IS NULL ORDER BY c.id LIMIT %s""", (EMBED_CAP,)).fetchall()
        for i in range(0, len(todo), 20):
            batch = todo[i:i + 20]
            vectors = embed_documents([(t, x) for _, t, x in batch])
            if vectors is None:
                print("Daily embedding quota used up. Re-run this notebook tomorrow; it will resume.")
                break
            for (cid, _, _), v in zip(batch, vectors):
                db.execute("UPDATE chunks SET embedding = %s::vector WHERE id = %s", (str(v), cid))
            db.commit()
            time.sleep(15)        # stays under about 100 embedded texts per minute
        db.execute("""INSERT INTO meta VALUES ('corpus_version', %s)
                      ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value""", (date.today().isoformat(),))
        db.commit()
        total, left = db.execute("SELECT count(*), count(*) FILTER (WHERE embedding IS NULL) FROM chunks").fetchone()
        print(f"DONE. chunks={total}, still to embed={left}")


if __name__ == "__main__":
    main()
