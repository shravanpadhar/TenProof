"""Turns fact requests into evidence. Never substitutes a period and never guesses."""
from . import calc
from .config import COMPANIES, METRICS

YTD_WORDS = {"Q2": "first six months", "Q3": "first nine months"}


class NotReported(Exception):
    pass


def period_name(year, period):
    return f"FY{year}" if period == "FY" else f"{period} FY{year}"


def describe(ticker, metric, year, period):
    return f"{COMPANIES[ticker]['name']} {METRICS[metric][0]}, {period_name(year, period)}"


def filing_url(ticker, accession):
    return (f"https://www.sec.gov/Archives/edgar/data/{COMPANIES[ticker]['cik']}/"
            f"{accession.replace('-', '')}/{accession}-index.htm")


def fact_evidence(row):
    label = describe(row["ticker"], row["metric"], row["fiscal_year"], row["fiscal_period"])
    if row["span"] == "YTD":
        label = label.rsplit(", ", 1)[0] + f", {YTD_WORDS[row['fiscal_period']]} of FY{row['fiscal_year']}"
    return {"kind": "fact", "label": label, "value": str(row["value"]), "unit": row["unit"],
            "display": calc.fmt(row["value"], row["unit"]), "metric": row["metric"], "ticker": row["ticker"],
            "fiscal_year": row["fiscal_year"], "fiscal_period": row["fiscal_period"], "span": row["span"],
            "start_date": row["start_date"], "end_date": row["end_date"], "concept": row["concept"],
            "url": filing_url(row["ticker"], row["accession"])}


class FactTable:
    """All rows for the companies and metrics of one question, plus the evidence built from them."""

    def __init__(self, rows):
        self.rows = {(r["ticker"], r["metric"], r["fiscal_year"], r["fiscal_period"], r["span"]): r for r in rows}
        self.evidence, self.visible, self._ids, self._n = {}, [], {}, {"F": 0, "K": 0}

    def _add(self, prefix, key, item):
        if key not in self._ids:
            self._n[prefix] += 1
            self._ids[key] = f"{prefix}{self._n[prefix]}"
            self.evidence[self._ids[key]] = item
        return self._ids[key]

    def _show(self, evidence_id):
        if evidence_id not in self.visible:
            self.visible.append(evidence_id)
        return evidence_id

    def _parts(self, ticker, metric, year, period):
        """One row, or two rows to subtract."""
        get = lambda p, span: self.rows.get((ticker, metric, year, p, span))
        name = describe(ticker, metric, year, period)
        if METRICS[metric][1] == "instant":          # a fourth quarter ends on the year-end balance sheet
            row = get("FY" if period == "Q4" else period, "INSTANT")
            if row:
                return [row]
            raise NotReported(f"{name}: not reported in the loaded data.")
        if period != "Q4":
            row = get(period, "FY" if period == "FY" else "Q")
            if row:
                return [row]
        pair = {"Q2": (get("Q2", "YTD"), get("Q1", "Q")), "Q3": (get("Q3", "YTD"), get("Q2", "YTD")),
                "Q4": (get("FY", "FY"), get("Q3", "YTD"))}.get(period)
        if not pair or not all(pair):
            raise NotReported(f"{name}: not reported in the loaded data.")
        if metric == "eps_diluted":
            raise NotReported(f"{name}: not reported separately, and EPS cannot be calculated by subtraction.")
        if pair[0]["concept"] != pair[1]["concept"]:
            raise NotReported(f"{name}: cannot be derived, because the parts use different SEC tags.")
        return list(pair)

    def _latest(self, ticker, metric, period):
        """Newest (year, period) that can be answered. Used only when the visitor named no year."""
        seen = {}
        for (t, m, year, p, _), r in self.rows.items():
            if (t, m) == (ticker, metric):
                seen[(year, p)] = r["end_date"]
        for (year, p), _ in sorted(seen.items(), key=lambda kv: kv[1], reverse=True):
            if period and p != ("FY" if period == "Q4" else period):
                continue
            try:
                self._parts(ticker, metric, year, period or p)
                return year, period or p
            except NotReported:
                continue
        raise NotReported(f"{COMPANIES[ticker]['name']} {METRICS[metric][0]}: not reported in the loaded data.")

    def lookup(self, ticker, metric, year, period):
        """Returns an evidence id, or raises NotReported."""
        if year is None:
            year, period = self._latest(ticker, metric, period)
        period = period or "FY"
        parts = self._parts(ticker, metric, year, period)
        ids = [self._add("F", (ticker, metric, r["fiscal_year"], r["fiscal_period"], r["span"]), fact_evidence(r))
               for r in parts]
        if len(parts) == 1:
            return self._show(ids[0])
        # The year-to-date inputs stay out of `visible`: the model could mistake nine months for a quarter.
        value, unit = calc.run("difference", parts)
        return self._show(self._add("K", (ticker, metric, year, period, "derived"), {
            "kind": "calc", "op": "difference", "derived_quarter": True, "inputs": ids, "value": str(value),
            "unit": unit, "display": calc.fmt(value, unit), "end_date": parts[0]["end_date"],
            "label": describe(ticker, metric, year, period), "note": "calculated, not reported"}))

    def _origin(self, evidence_id):
        """(ticker, metric, covers a full year, end date, period) of a fact or a derived quarter."""
        e = self.evidence[evidence_id]
        first = self.evidence[e["inputs"][0]] if e["kind"] == "calc" else e
        annual = e.get("span") == "FY"               # balance-sheet dates compare freely, flows do not
        return first["ticker"], first["metric"], annual, e["end_date"], e["label"].rsplit(", ", 1)[1]

    def calculate(self, op, ids):
        """Returns a K id, or raises CalcError if the inputs do not belong together."""
        info = [self._origin(i) for i in ids]
        same = lambda n: len({x[n] for x in info}) == 1
        if len(set(ids)) != len(ids):
            raise calc.CalcError("the same value was used twice")
        if op == "pct_change":
            if len(ids) != 2 or not (same(0) and same(1) and same(2)) or same(3):
                raise calc.CalcError("a percent change needs one measure in two like periods")
            ids = sorted(ids, key=lambda i: self.evidence[i]["end_date"], reverse=True)    # always [new, old]
        elif op == "share_pct":
            if not (same(0) and same(4)):
                raise calc.CalcError("a share needs one company and one period")
        elif not (same(1) or same(4)):
            raise calc.CalcError("values of different measures and periods cannot be combined")
        value, unit = calc.run(op, [self.evidence[i] for i in ids])
        names = [self.evidence[i]["label"] for i in ids]
        label = {"pct_change": "Percent change: {0} compared with {1}", "difference": "{0} minus {1}",
                 "share_pct": "{0} as a share of {1}"}.get(op, "Sum of " + " and ".join(names)).format(*names)
        return self._show(self._add("K", (op, *ids), {
            "kind": "calc", "op": op, "inputs": list(ids), "value": str(value), "unit": unit,
            "display": calc.fmt(value, unit), "label": label, "note": "calculated from reported values"}))


def gather(db, requests, calcs):
    """requests/calcs come from a validated plan. Returns (evidence, visible ids, missing messages)."""
    if not requests:
        return {}, [], []
    table = FactTable(db.facts({r.ticker for r in requests}, {r.metric for r in requests}))
    ids, missing = [], []
    for r in requests[:8]:
        try:
            ids.append(table.lookup(r.ticker, r.metric, r.fiscal_year, r.fiscal_period))
        except NotReported as e:
            ids.append(None)
            missing.append(str(e))
    for c in calcs[:4]:
        args = [ids[a] if 0 <= a < len(ids) else None for a in c.args]
        if None in args:
            continue                      # the missing value is already listed
        try:
            table.calculate(c.op, args)
        except calc.CalcError as e:
            missing.append(f"A calculation was skipped: {e}.")
    return table.evidence, table.visible, list(dict.fromkeys(missing))
