"""Cache key, visitor identity and daily limits."""
import hashlib
import hmac
import re
from datetime import datetime, timedelta, timezone

from .config import CHECKS_PER_VISITOR, MAX_QUESTION, MIN_QUESTION, PROMPT_VERSION, QUESTIONS_PER_VISITOR
from .models import AppError


def clean_question(text):
    text = re.sub(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if not MIN_QUESTION <= len(text) <= MAX_QUESTION:
        raise AppError("INVALID_QUESTION", f"Use {MIN_QUESTION} to {MAX_QUESTION} characters.")
    return text


def question_key(question, corpus_version):
    normal = question.lower().rstrip(" ?.!")
    return hashlib.sha256(f"{normal}|{corpus_version}|{PROMPT_VERSION}".encode()).hexdigest()


def visitor_id(ip, secret):
    return hmac.new(secret.encode(), ip.encode(), hashlib.sha256).hexdigest()[:32]


def _today():
    now = datetime.now(timezone.utc)
    reset = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return now.date().isoformat(), reset.isoformat().replace("+00:00", "Z")


def count_question(db, visitor, cap):
    day, reset = _today()
    if db.bump(f"ip:{visitor}:{day}") > QUESTIONS_PER_VISITOR:
        raise AppError("VISITOR_LIMIT", f"You have used today's {QUESTIONS_PER_VISITOR} new questions. "
                                        "Saved answers still work.", reset, 429)
    total = db.bump(f"questions:{day}")
    if total == 1:
        db.purge_counters()
    if total > cap:
        raise AppError("DAILY_LIMIT", "Today's free AI quota is used up.", reset, 429)


def count_check(db, visitor):
    day, reset = _today()
    if db.bump(f"check:{visitor}:{day}") > CHECKS_PER_VISITOR:
        raise AppError("CHECK_LIMIT", f"You have used today's {CHECKS_PER_VISITOR} claim checks.", reset, 429)
