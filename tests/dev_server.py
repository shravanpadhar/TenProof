"""The real API on in-memory demo data, for working on the website. No keys, database or network.

python tests/dev_server.py        then, in frontend/:  BACKEND_ORIGIN=http://127.0.0.1:8000 npm run dev
Demo passages and most values are invented (see fakes.py). Nothing here can reach the real database.
"""
import os
import time

import conftest  # noqa: F401  (sets sys.path)
import main
from fakes import FakeDatabase, FakeLLM, draft, fixed, make_plan, support
from tenproof import graph, limits
from tenproof.models import AppError

REV = make_plan(facts=[("AAPL", "revenue", 2026, "FY"), ("AAPL", "revenue", 2025, "FY")], calcs=[("pct_change", [0, 1])])
GROWTH = ("Apple's revenue rose {{K1|abs}} to {{F1}} in fiscal 2026.", ["F1", "K1"])
QUOTE = [("C1", "cloud revenue increased 21% driven by demand for the company's services")]
SCRIPTS = {
    "apple": dict(plan=REV, compose=draft(GROWTH, ("Apple's revenue was {{F2}} in fiscal 2025.", ["F2"]))),
    "microsoft": dict(plan=make_plan("both", tickers=["MSFT"], facts=[("MSFT", "revenue", 2026, "Q4")], searches=["cloud"]),
                      compose=draft(("Microsoft's revenue was {{K1}} in Q4 of fiscal 2026.", ["K1"]),
                                    ("Microsoft's cloud revenue increased 21% in fiscal year 2026.", ["C1"], QUOTE)),
                      support=support("yes")),
    "dropped": dict(plan=REV, compose=draft(GROWTH, ("Apple's revenue was $999 billion in fiscal 2026.", ["F1"])),
                    repair=fixed((0, "Apple's revenue was $999 billion in fiscal 2026.", ["F1"]))),
    "buy": dict(plan=make_plan("refuse", "advice", tickers=["NVDA"])),
    "tesla": dict(plan=make_plan("refuse", "other_company", tickers=[])),
    "2012": dict(plan=make_plan(facts=[("AAPL", "revenue", 2012, "FY")])),
}


class DemoLLM(FakeLLM):
    def __init__(self, cfg=None, groq_only=False, delay=0.7):
        super().__init__(groq_only)
        self.delay = delay

    def complete_json(self, system, user, schema, purpose):
        time.sleep(self.delay)
        if purpose == "plan":
            q = user.lower()
            word = next((w for w in ("down", "limit", *SCRIPTS) if w in q and w != "apple"), "apple" if "apple" in q else "tesla")
            if word == "limit":
                raise AppError("VISITOR_LIMIT", "You have used today's 10 new questions. Saved answers still work.",
                               "2026-12-29T00:00:00Z", 429)
            self.replies = {k: [v] for k, v in SCRIPTS.get(word, {}).items()}
        return super().complete_json(system, user, schema, purpose)


db = FakeDatabase()
if not os.getenv("EMPTY"):
    for n, q in enumerate(["How did Apple's revenue change in fiscal 2026?", "What was Microsoft's Q4 revenue, and what drove cloud?"]):
        out = graph.answer(q, db, DemoLLM(delay=0))
        db.save_answer(f"demo-{n}", limits.question_key(q, "demo"), q, out["status"], out["payload"], out["trace"], True)

if os.getenv("DEMO_EVALS"):         # fills /evals for layout work; the model name says it is not a result
    from evals import mutation, run
    from fakes import FACTS
    meta = {"git_sha": "demo", "model": "DEMO DATA, NOT A RESULT", "created_at": "2026-12-28"}
    result, missed = mutation.inject(mutation.template_claims(FACTS))
    db.evals["mutation"] = {**meta, "metrics": {"templates": result, "golden_claims": None}, "cases": missed}
    case = {"id": "x", "kind": "fact", "question": "Demo question that failed", "status": "refused", "expected": "1",
            "correct": False, "draft_correct": False, "claims": [], "dropped": 0, "drafted": 1, "seconds": 1.0}
    db.evals["golden"] = {**meta, "metrics": run.summarise([case], 7), "cases": [case]}

if __name__ == "__main__":
    import uvicorn
    os.environ.update(DATABASE_URL="demo", IP_HASH_SECRET="demo", GROQ_API_KEY="demo")
    main.connect, main.make_llm = db.connect, DemoLLM
    uvicorn.run(main.app, host="127.0.0.1", port=int(os.getenv("PORT", "8000")), log_level="warning")
