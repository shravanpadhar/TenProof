"""Shapes of AI replies and API bodies. frontend/lib/types.ts mirrors the answer payload."""
from typing import Literal, Optional

from pydantic import BaseModel, Field

Ticker = Literal["AAPL", "MSFT", "NVDA"]
Period = Literal["FY", "Q1", "Q2", "Q3", "Q4"]
Metric = Literal["revenue", "cost_of_revenue", "gross_profit", "operating_income", "net_income", "rnd_expense",
                 "eps_diluted", "operating_cash_flow", "capex", "share_repurchases", "total_assets",
                 "total_liabilities", "shareholders_equity", "cash", "inventory"]
RefuseReason = Literal["advice", "prediction", "other_company", "not_in_filings", "unclear"]


class AppError(Exception):
    """An error whose code and message are safe to show to a visitor."""

    def __init__(self, code, message, retry_at=None, status=400):
        super().__init__(code)
        self.code, self.message, self.retry_at, self.status = code, message, retry_at, status

    def body(self):
        out = {"code": self.code, "message": self.message}
        if self.retry_at:
            out["retry_at"] = self.retry_at
        return out


# ---------- AI replies ----------
class FactRequest(BaseModel):
    ticker: Ticker
    metric: Metric
    fiscal_year: Optional[int]
    fiscal_period: Optional[Period]


class CalcRequest(BaseModel):
    op: Literal["pct_change", "difference", "share_pct", "sum"]
    args: list[int]


class Plan(BaseModel):
    route: Literal["facts", "text", "both", "refuse"]
    refuse_reason: Optional[RefuseReason]
    tickers: list[Ticker]
    facts: list[FactRequest]
    calcs: list[CalcRequest]
    searches: list[str]


class Quote(BaseModel):
    chunk: str
    text: str


class DraftClaim(BaseModel):
    text: str
    evidence: list[str]
    quotes: list[Quote]


class Draft(BaseModel):
    claims: list[DraftClaim]
    not_answered: Optional[str]


class RepairedClaim(DraftClaim):
    index: int


class Repair(BaseModel):
    claims: list[RepairedClaim]


class SupportItem(BaseModel):
    index: int
    verdict: Literal["yes", "partly", "no"]
    missing: Optional[str]


class Support(BaseModel):
    items: list[SupportItem]


# ---------- API bodies ----------
class AskBody(BaseModel):
    question: str = Field(max_length=2000)      # the friendly 3-300 rule is applied after cleaning


class CheckBody(BaseModel):
    claim_index: int = Field(ge=0, le=20)
    text: str = Field(min_length=1, max_length=600)
