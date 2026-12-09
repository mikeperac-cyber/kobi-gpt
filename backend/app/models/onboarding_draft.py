from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.core.text import tr_fold
from app.models.company import CERTS, TR_PROVINCES
from app.models.product_draft import ProductDraftOut


class OnboardingDraftIn(BaseModel):
    text: str = Field(min_length=10, max_length=2000)
    photos: list[str] = Field(default_factory=list, max_length=3)


class CompanyGuess(BaseModel):
    """What the producer said about their company. Numbers only when they said them."""
    name: str | None = Field(default=None, max_length=160)
    city: str | None = Field(default=None, max_length=60)
    sector: Literal["tekstil", "gida", "otomotiv_yan_sanayi", "diger"] | None = None
    description_tr: str | None = Field(default=None, max_length=1500)
    founded_year: int | None = None
    employee_count: int | None = None
    certifications: list[str] = Field(default_factory=list)
    min_order_note: str | None = Field(default=None, max_length=300)


class OnboardingDraftOut(BaseModel):
    company: CompanyGuess = Field(default_factory=CompanyGuess)
    product: ProductDraftOut = Field(default_factory=ProductDraftOut)


_PROVINCE = {tr_fold(p): p for p in TR_PROVINCES}
_CERT = {tr_fold(c): c for c in CERTS}


def clean(d: OnboardingDraftOut) -> OnboardingDraftOut:
    """Keeps only values the setup form accepts: a real province, a listed certificate, a plausible year and size."""
    c = d.company
    c.city = _PROVINCE.get(tr_fold(c.city or ""))
    c.certifications = list(dict.fromkeys(_CERT[k] for k in (tr_fold(x) for x in c.certifications) if k in _CERT))
    if c.founded_year is not None and not 1800 <= c.founded_year <= date.today().year:
        c.founded_year = None
    if c.employee_count is not None and not 1 <= c.employee_count <= 100000:
        c.employee_count = None
    return d
