"""Error-injection test: break correct claims on purpose and count how many the verifier catches. No AI calls.

Part 1 builds one simple sentence per stored fact. Part 2 breaks the claims of the latest golden run.
The two are reported separately, because template sentences are easier than real ones.
Run: python -m evals.mutation   (DATABASE_URL = owner role)
"""
import random
import re

from tenproof import facts
from tenproof.config import COMPANIES
from tenproof.verifier import NUMBER, SLOT, YEAR, check_claim, metrics_in, numbers, render

from .common import record, open_owner_db

# One wording per metric that the verifier recognises. "cash" has no reserved words, so nothing is swapped to it.
WORDS = {"revenue": "revenue", "cost_of_revenue": "cost of revenue", "gross_profit": "gross profit",
         "operating_income": "operating income", "net_income": "net income",
         "rnd_expense": "research and development expense", "eps_diluted": "diluted EPS",
         "operating_cash_flow": "operating cash flow", "capex": "capital expenditure",
         "share_repurchases": "share repurchases", "total_assets": "total assets",
         "total_liabilities": "total liabilities", "shareholders_equity": "shareholders' equity",
         "cash": "cash and cash equivalents", "inventory": "inventory"}
SCALES = ["million", "billion", "trillion"]
NAMES = re.compile("|".join(c["name"] for c in COMPANIES.values()))


def number_spans(text):
    """Places of real numbers: years, quarters and form names are not numbers."""
    shown = {n[3] for n in numbers(text)}
    return [m for m in NUMBER.finditer(text) if m[0].strip() in shown]


def change_digit(text, rng):
    spans = number_spans(text)
    if not spans:
        return None
    m = rng.choice(spans)
    places = [i for i in range(m.start("num"), m.end("num")) if text[i].isdigit()]
    i = rng.choice(places)
    return text[:i] + rng.choice([d for d in "0123456789" if d != text[i]]) + text[i + 1:]


def change_scale(text, rng):
    found = [m for m in number_spans(text) if (m["suf"] or "").lower() in SCALES]
    if not found:
        return None
    m = rng.choice(found)
    new = rng.choice([s for s in SCALES if s != m["suf"].lower()])
    return text[:m.start("suf")] + new + text[m.end("suf"):]


def change_company(text, rng):
    named = set(NAMES.findall(text))
    other = [c["name"] for c in COMPANIES.values() if c["name"] not in named]
    if not named or not other:
        return None
    return text.replace(rng.choice(sorted(named)), rng.choice(other))


def change_year(text, rng):
    m = YEAR.search(text)
    if not m:
        return None
    group = 1 if m[1] else 2
    year = int(m[group]) + rng.choice([-1, 1])      # may hit another cited year: a known limit, so count it
    return text[:m.start(group)] + f"{year:02d}" + text[m.end(group):]


def change_metric(text, rng):
    named = [m for m in metrics_in(text) if WORDS[m] in text]
    if not named:
        return None
    old = rng.choice(sorted(named))
    return text.replace(WORDS[old], WORDS[rng.choice([m for m in WORDS if m not in ("cash", *metrics_in(text))])])


MUTATIONS = {"digit": change_digit, "company": change_company, "metric": change_metric, "year": change_year,
             "scale": change_scale}


def template_claims(rows):
    for row in rows:
        if row["span"] == "YTD":
            continue                                # never shown to visitors as a value of its own
        ev = {"F1": facts.fact_evidence(row)}
        when = facts.period_name(row["fiscal_year"], row["fiscal_period"])
        text = f"{COMPANIES[row['ticker']]['name']}'s {WORDS[row['metric']]} was {{{{F1}}}} in {when}."
        yield {"text": render(text, ev), "evidence": ["F1"], "quotes": []}, ev


def inject(pairs, seed=10):
    """pairs: (claim, evidence). Returns (metrics, missed cases)."""
    rng, by_kind, missed, total, rejected = random.Random(seed), {}, [], 0, 0
    for claim, evidence in pairs:
        total += 1
        issues = check_claim(claim, evidence)
        if issues:
            rejected += 1
            missed.append({"kind": "correct claim rejected", "text": claim["text"], "issues": issues})
            continue
        for kind, mutate in MUTATIONS.items():
            text = mutate(claim["text"], rng)
            if text is None or text == claim["text"]:
                continue
            row = by_kind.setdefault(kind, {"injected": 0, "caught": 0})
            row["injected"] += 1
            if check_claim({**claim, "text": text}, evidence):
                row["caught"] += 1
            else:
                missed.append({"kind": kind, "original": claim["text"], "text": text})
    return {"claims": total, "correct_rejected": rejected, "by_kind": by_kind,
            "injected": sum(r["injected"] for r in by_kind.values()),
            "caught": sum(r["caught"] for r in by_kind.values())}, missed


def golden_claims(run):
    for case in (run or {}).get("cases", []):
        for claim in case.get("claims", []):
            yield claim, case["evidence"]


def main():
    with open_owner_db() as db:
        rows = db.facts(list(COMPANIES), list(WORDS))
        if not rows:
            raise SystemExit("No facts are loaded. Run ingestion first.")
        templates, missed = inject(template_claims(rows))
        metrics, cases = {"templates": templates, "golden_claims": None}, [{"set": "templates", **m} for m in missed]
        pairs = list(golden_claims(db.latest_eval("golden")))
        if pairs:
            metrics["golden_claims"], missed = inject(pairs)
            cases += [{"set": "golden_claims", **m} for m in missed]
        record(db, "mutation", "none (fixed rules)", metrics, cases)
    for name, m in metrics.items():
        if m:
            print(f"{name}: {m['claims']} claims, {m['caught']} of {m['injected']} injected errors caught, "
                  f"{m['correct_rejected']} correct claims rejected")
        else:
            print(f"{name}: not run yet (needs a golden run)")


if __name__ == "__main__":
    main()
