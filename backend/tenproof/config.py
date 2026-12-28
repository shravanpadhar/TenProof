"""Fixed lists and environment settings. Nothing here talks to the network."""
import os
from dataclasses import dataclass

PROMPT_VERSION = "1"          # change it whenever a prompt or a rule changes: it is part of the cache key

COMPANIES = {
    "AAPL": {"name": "Apple", "cik": 320193},
    "MSFT": {"name": "Microsoft", "cik": 789019},
    "NVDA": {"name": "NVIDIA", "cik": 1045810},
}
METRICS = {                   # metric -> (words used in labels, "flow" or "instant")
    "revenue": ("revenue", "flow"),
    "cost_of_revenue": ("cost of revenue", "flow"),
    "gross_profit": ("gross profit", "flow"),
    "operating_income": ("operating income", "flow"),
    "net_income": ("net income", "flow"),
    "rnd_expense": ("research and development expense", "flow"),
    "eps_diluted": ("diluted EPS", "flow"),
    "operating_cash_flow": ("operating cash flow", "flow"),
    "capex": ("capital expenditure", "flow"),
    "share_repurchases": ("share repurchases", "flow"),
    "total_assets": ("total assets", "instant"),
    "total_liabilities": ("total liabilities", "instant"),
    "shareholders_equity": ("shareholders' equity", "instant"),
    "cash": ("cash and cash equivalents", "instant"),
    "inventory": ("inventory", "instant"),
}
# Google requires a paid service for visitors here, so they are served by Groq only.
GROQ_ONLY_COUNTRIES = frozenset(
    "AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE "
    "IS LI NO GB CH".split())

MIN_QUESTION, MAX_QUESTION = 3, 300
QUESTIONS_PER_VISITOR = 10
CHECKS_PER_VISITOR = 200
REQUEST_SECONDS = 60


@dataclass(frozen=True)
class Settings:
    database_url: str
    gemini_key: str
    groq_key: str
    ip_secret: str
    gemini_model: str
    groq_model: str
    embed_model: str
    daily_cap: int


def settings():
    env = lambda name, default="": os.getenv(name, "").strip() or default
    return Settings(
        database_url=env("DATABASE_URL"),
        gemini_key=env("GEMINI_API_KEY"),
        groq_key=env("GROQ_API_KEY"),
        ip_secret=env("IP_HASH_SECRET"),
        gemini_model=env("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        groq_model=env("GROQ_MODEL", "openai/gpt-oss-120b"),
        embed_model=env("EMBED_MODEL", "gemini-embedding-2"),
        daily_cap=int(env("DAILY_QUESTION_CAP", "100")),
    )
