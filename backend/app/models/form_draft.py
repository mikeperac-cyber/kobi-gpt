"""'The app drafts, you check': AI guesses for the hand-filled lead and cash forms, cleaned to what the forms accept."""
import re
from datetime import date

from pydantic import BaseModel, Field

from app.core.text import EMAIL_ANY

CURRENCIES = ("TRY", "EUR", "USD")
CATEGORIES = ("supplier", "tax", "sgk", "loan", "rent", "energy", "other")


class FormDraftIn(BaseModel):
    text: str = Field(min_length=5, max_length=3000)


class LeadGuess(BaseModel):
    company_name: str | None = Field(default=None, max_length=200)
    country: str | None = None
    contact_name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    website: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=2000)


class MoneyGuess(BaseModel):
    kind: str | None = None
    counterparty: str | None = Field(default=None, max_length=200)
    amount: float | None = None
    currency: str | None = None
    due_date: str | None = None
    issue_date: str | None = None
    invoice_no: str | None = Field(default=None, max_length=60)
    description: str | None = Field(default=None, max_length=500)
    category: str | None = None


def _iso(v: str | None) -> str | None:
    try:
        return date.fromisoformat((v or "").strip()).isoformat()
    except ValueError:
        return None


def clean_lead(g: LeadGuess, text: str) -> LeadGuess:
    c = (g.country or "").strip().upper()
    g.country = c if re.fullmatch(r"[A-Z]{2}", c) else None
    e = (g.email or "").strip()
    # an address must really be in what the producer pasted: never a guessed one
    g.email = e if e and EMAIL_ANY.fullmatch(e) and e.lower() in text.lower() else None
    return g


def clean_money(g: MoneyGuess) -> MoneyGuess:
    g.kind = g.kind if g.kind in ("receivable", "payable") else None
    g.currency = (g.currency or "").upper() if (g.currency or "").upper() in CURRENCIES else None
    g.amount = g.amount if g.amount and 0 < g.amount <= 1_000_000_000 else None
    g.due_date, g.issue_date = _iso(g.due_date), _iso(g.issue_date)
    g.category = g.category if g.category in CATEGORIES else None
    return g
