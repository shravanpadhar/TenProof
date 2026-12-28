"""Saves the eight example answers for the home page. Only fully verified answers are kept.

Run: python -m evals.make_examples   (DATABASE_URL = owner role, plus the AI keys)
"""
import secrets
import time

from tenproof import graph, limits
from tenproof.config import settings
from tenproof.llm import LLM
from tenproof.models import AppError

from .common import open_owner_db

QUESTIONS = [
    "How much did Apple's revenue grow in fiscal 2026 compared with fiscal 2025?",
    "What was NVIDIA's gross margin in fiscal 2026?",
    "What was Microsoft's revenue in Q4 of fiscal 2026?",
    "What drove the growth of Microsoft's cloud revenue in fiscal 2026?",
    "What does NVIDIA say about export controls?",
    "Compare the research and development expense of Apple and Microsoft in fiscal 2026.",
    "How much did Microsoft spend on capital expenditure in fiscal 2026, and how did it change from fiscal 2025?",
    "What does Apple say about its dependence on suppliers?",
]


def main():
    ids = []
    for question in reversed(QUESTIONS):             # newest first on the site, so the first question is saved last
        with open_owner_db() as db:
            try:
                out = graph.answer(question, db, LLM(settings(), seconds=300, min_interval=7))
            except AppError as e:
                print(f"SKIP {e.code}: {question}")
                continue
            if out["status"] != "verified":
                print(f"SKIP {out['status']}: {question}")
                continue
            answer_id = secrets.token_urlsafe(9)
            db.save_answer(answer_id, limits.question_key(question, db.corpus_version()), question, out["status"],
                           out["payload"], out["trace"], is_example=True)
            ids.append(answer_id)
            print(f"OK   /a/{answer_id}  {question}")
        time.sleep(7)
    if ids:
        with open_owner_db() as db:                  # older examples stay readable, but leave the home page
            db.conn.execute("UPDATE answers SET is_example = false WHERE is_example AND NOT (id = ANY(%s))", (ids,))
    print(f"{len(ids)} of {len(QUESTIONS)} examples saved.")
    if len(ids) < len(QUESTIONS):
        print("Run this again, or change a question that is not fully verified.")


if __name__ == "__main__":
    main()
