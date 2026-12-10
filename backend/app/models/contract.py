from typing import Literal

from pydantic import BaseModel, Field


class TermsOut(BaseModel):
    """The only thing the AI may produce: values for fixed fields, read from the producer's notes. Never clause text."""
    payment_terms: Literal["cash_advance", "advance_30_70", "lc", "cad"] | None = None
    incoterm: Literal["EXW", "FCA", "FOB", "CIF", "DAP"] | None = None
    incoterm_place: str | None = Field(default=None, max_length=80)
    delivery_weeks: int | None = None
    governing_law: Literal["tr", "cisg_tr"] | None = None
    forum: Literal["istac", "icc", "courts_tr"] | None = None
    term_years: int | None = None
    purpose: str | None = Field(default=None, max_length=200)
