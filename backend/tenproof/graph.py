"""plan -> gather -> compose -> verify -> (repair once) -> finalise. Nodes are plain functions."""
import re
import time
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from . import facts, prompts, retrieval
from .config import COMPANIES
from .models import AppError, Draft, Plan, Repair, Support
from .trace import Trace
from .verifier import SLOT, YEAR, check_claim, render

REFUSALS = {
    "advice": ("TenProof reports what filings say. It does not give investment advice.",
               "What was {name}'s net income in the latest fiscal year?"),
    "prediction": ("TenProof reports what filings say. It does not make predictions.",
                   "How did {name}'s revenue change in the latest fiscal year?"),
    "other_company": ("Only Apple, Microsoft and NVIDIA filings are loaded.",
                      "What was {name}'s revenue in the latest fiscal year?"),
    "not_in_filings": ("The loaded filings do not answer this.", None),
    "unclear": ("TenProof could not tell what to look up. Name a company and a measure or topic.",
                "What was {name}'s revenue in the latest fiscal year?"),
}


class State(TypedDict, total=False):
    question: str
    filings: list
    periods: list
    plan: Any
    evidence: dict
    visible: list
    missing: list
    passed: list
    failed: list
    to_check: list
    first_draft: list
    retrieved: list
    repaired: bool
    incomplete: bool
    status: str
    payload: dict


class Deps:
    def __init__(self, db, llm, trace):
        self.db, self.llm, self.trace = db, llm, trace

    def ask(self, name, prompt, schema, purpose):
        """One traced AI call."""
        self.llm.time_left()
        with self.trace.span(name) as row:
            reply, usage = self.llm.complete_json(*prompt, schema, purpose)
            row.update({k: usage.get(k) for k in ("provider", "model", "input_tokens", "output_tokens")})
            if usage.get("notes"):
                row["note"] = "; ".join(usage["notes"])
        return reply


def corpus_summary(periods):
    out = []
    for ticker in COMPANIES:
        rows = [p for p in periods if p["ticker"] == ticker]
        if rows:
            last = max(rows, key=lambda p: p["end_date"])
            out.append(f"{ticker} FY{min(p['fiscal_year'] for p in rows)} to "
                       f"{facts.period_name(last['fiscal_year'], last['fiscal_period'])} (latest)")
    return "; ".join(out) or "none"


# ---------- nodes ----------
def plan(state, deps):
    return {"plan": deps.ask("plan", prompts.plan(state["question"], corpus_summary(state["periods"])), Plan, "plan")}


def _search_years(state):
    """Fiscal years named in the question or the plan, if filings for them are loaded."""
    p = state["plan"]
    years = {f.fiscal_year for f in p.facts if f.fiscal_year}
    years |= {int(a or "20" + b) for a, b in YEAR.findall(state["question"])}
    return sorted(years & {f["fiscal_year"] for f in state["filings"] if f["ticker"] in p.tickers}) or None


def gather(state, deps):
    p = state["plan"]
    tickers = list(dict.fromkeys(p.tickers or [f.ticker for f in p.facts]))
    phrases = (p.searches or [state["question"]]) if p.route in ("text", "both") and tickers else []
    deps.llm.time_left()

    def get_facts():
        with deps.trace.span("facts") as row:
            out = facts.gather(deps.db, p.facts, p.calcs)
            row["note"] = f"{len(out[1])} values, {len(out[2])} not available"
            return out

    def get_text():
        if not phrases:
            return []
        with deps.trace.span("search") as row:
            keep = 4 if deps.llm.groq_only else 5           # Groq allows fewer tokens per minute
            rows, dense = retrieval.search(deps.db, phrases, tickers, _search_years(state), deps.llm.embed, keep)
            row["note"] = f"{len(rows)} passages, {'vector and keyword' if dense else 'keyword-only'} search"
            return rows

    with ThreadPoolExecutor(2) as pool:
        a, b = pool.submit(get_facts), pool.submit(get_text)
        (evidence, visible, missing), rows = a.result(), b.result()
    chunks = retrieval.chunk_evidence(rows)
    return {"evidence": {**evidence, **chunks}, "visible": visible + list(chunks), "missing": missing,
            "retrieved": [r["content"] for r in rows]}


def _claim(draft, order, evidence):
    """Fill the slots and list every id the claim really uses."""
    template = draft.text.strip()
    ids = [i.strip() for i in draft.evidence] + [m[1] for m in SLOT.finditer(template)] + [q.chunk for q in draft.quotes]
    return {"order": order, "template": template, "text": render(template, evidence),
            "evidence": list(dict.fromkeys(ids)), "issues": [],
            "quotes": [{"chunk": q.chunk, "text": prompts.unescape(q.text)} for q in draft.quotes]}


def _block(state):
    return prompts.evidence_block(state["evidence"], state["visible"], state["missing"])


def compose(state, deps):
    draft = deps.ask("compose", prompts.compose(state["question"], _block(state)), Draft, "compose")
    claims = [_claim(c, n, state["evidence"]) for n, c in enumerate(draft.claims[:5]) if c.text.strip()]
    return {"to_check": claims, "first_draft": [dict(c) for c in claims], "passed": [], "failed": [],
            "repaired": False, "incomplete": bool(draft.not_answered)}


def rule_issues(claim, state):
    """The fixed rules, plus one: a claim may cite only evidence that the writer was shown."""
    issues = check_claim(claim, state["evidence"])
    for i in claim["evidence"]:
        if i in state["evidence"] and i not in state["visible"]:
            issues.append({"code": "UNKNOWN_EVIDENCE", "detail": f"{i} is only an input of a calculation."})
    return issues


def _checked_text(claim, evidence):
    """Claim text for the support check, with values from slots marked as already verified."""
    return re.sub(SLOT, lambda m: render(m[0], evidence) + " [checked]", claim["template"])


def verify(state, deps):
    claims = state["to_check"]
    with deps.trace.span("rules") as row:
        for c in claims:
            c["issues"] = rule_issues(c, state)
        failed = [c for c in claims if c["issues"]]
        row["note"] = f"{len(claims) - len(failed)} of {len(claims)} passed"
    ok = [c for c in claims if not c["issues"]]
    # When a repair is coming anyway, the support check waits for it, so that one call covers everything.
    if failed and not state["repaired"]:
        return {"failed": failed, "passed": ok}
    by_text = [c for c in ok if c["quotes"]]
    if by_text:
        items = [(n, _checked_text(c, state["evidence"]), [q["text"] for q in c["quotes"]])
                 for n, c in enumerate(by_text)]
        reply = deps.ask("support check", prompts.support(items), Support, "support")
        verdicts = {i.index: i for i in reply.items}
        for n, c in enumerate(by_text):
            v = verdicts.get(n)
            if v is None or v.verdict != "yes":           # a missing verdict is a failure too
                c["issues"] = [{"code": "NOT_SUPPORTED",
                                "detail": "The quote does not fully support the wording of the claim."}]
    return {"passed": [c for c in ok if not c["issues"]], "failed": failed + [c for c in ok if c["issues"]]}


def repair(state, deps):
    failed = state["failed"]
    reply = deps.ask("repair", prompts.repair(state["question"], _block(state), failed), Repair, "repair")
    fixed = {c.index: _claim(c, failed[c.index]["order"], state["evidence"])
             for c in reply.claims if 0 <= c.index < len(failed) and c.text.strip()}
    # Passed claims go through again: their support check may still be open.
    return {"to_check": state["passed"] + list(fixed.values()), "passed": [], "repaired": True,
            "failed": [c for n, c in enumerate(failed) if n not in fixed]}


def recheck(state, deps):
    """Second and last verification. Claims the repair left out stay failed."""
    left_out = state["failed"]
    out = verify(state, deps)
    return {**out, "failed": left_out + out["failed"]}


def refusal(state, reason):
    message, suggestion = REFUSALS[reason]
    named = state["plan"].tickers
    name = COMPANIES[named[0] if named else "AAPL"]["name"]
    if reason == "not_in_filings":
        message += f" Loaded periods: {corpus_summary(state['periods'])}."
    return {"reason": reason, "message": message, "suggestion": suggestion and suggestion.format(name=name)}


def _with_inputs(ids, evidence):
    out, stack = {}, list(ids)
    while stack:
        i = stack.pop()
        if i in evidence and i not in out:
            out[i] = evidence[i]
            stack += evidence[i].get("inputs", [])
    return dict(sorted(out.items(), key=lambda kv: ("FKC".index(kv[0][0]), int(kv[0][1:]))))


def finalise(state, deps):
    passed = sorted(state.get("passed", []), key=lambda c: c["order"])
    failed = sorted(state.get("failed", []), key=lambda c: c["order"])
    missing, refused = state.get("missing", []), None
    if not passed:
        p = state["plan"]
        refused = refusal(state, (p.refuse_reason or "unclear") if p.route == "refuse" else "not_in_filings")
    incomplete = bool(passed) and (state.get("incomplete", False) or bool(missing))
    status = "refused" if refused else "partial" if failed or incomplete else "verified"
    public = lambda c: {k: c[k] for k in ("text", "evidence", "quotes", "issues")}
    return {"status": status, "payload": {
        "claims": [public(c) for c in passed], "dropped": len(failed), "dropped_claims": [public(c) for c in failed],
        "evidence": _with_inputs([i for c in passed for i in c["evidence"]], state.get("evidence", {})),
        "missing": missing, "incomplete": incomplete, "refusal": refused}}


# ---------- wiring ----------
def build(deps):
    g = StateGraph(State)
    for name, fn in (("plan_step", plan), ("gather", gather), ("compose", compose), ("verify", verify),
                     ("repair", repair), ("recheck", recheck), ("finalise", finalise)):
        g.add_node(name, partial(fn, deps=deps))
    g.add_edge(START, "plan_step")
    g.add_conditional_edges("plan_step", lambda s: "finalise" if s["plan"].route == "refuse" else "gather",
                            ["gather", "finalise"])
    g.add_conditional_edges("gather", lambda s: "compose" if s["visible"] else "finalise", ["compose", "finalise"])
    g.add_edge("compose", "verify")
    g.add_conditional_edges("verify", lambda s: "repair" if s["failed"] else "finalise", ["repair", "finalise"])
    g.add_edge("repair", "recheck")               # there is no edge back, so it can never loop twice
    g.add_edge("recheck", "finalise")
    g.add_edge("finalise", END)
    return g.compile()


STEP_NAMES = {"plan_step": "plan", "gather": "find", "compose": "write", "verify": "check", "repair": "repair",
              "recheck": "check"}


def run(question, db, llm):
    """Yields ("step", {...}) for each finished step, then ("result", state with status, payload and trace)."""
    trace = Trace()
    state = {"question": question, "filings": db.filings(), "periods": db.fact_periods()}
    if not state["periods"] and not state["filings"]:
        raise AppError("NO_DATA", "No filings are loaded yet.", status=503)
    start = time.monotonic()
    for update in build(Deps(db, llm, trace)).stream(state, stream_mode="updates"):
        for node, change in update.items():
            state.update(change or {})
            if node in STEP_NAMES:
                yield "step", {"name": STEP_NAMES[node], "status": "done",
                               "ms": round((time.monotonic() - start) * 1000)}
                start = time.monotonic()
    yield "result", {**state, "trace": trace.spans}


def answer(question, db, llm):
    """The same pipeline without streaming, for evaluation."""
    for kind, value in run(question, db, llm):
        if kind == "result":
            return value
