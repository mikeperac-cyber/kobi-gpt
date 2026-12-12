from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from app.core.markets import CountryCode
from app.core.text import normalize_phone

STATUSES = ["new", "draft_ready", "sent", "replied", "quoted", "won", "lost", "do_not_contact"]
PATCHABLE = {"new", "won", "lost", "do_not_contact"}  # the rest are set by the outreach flow


class LeadIn(BaseModel):
    company_name: str = Field(min_length=1, max_length=200)
    country: str = Field(pattern=r"^[A-Za-z]{2}$")
    contact_name: str = Field(default="", max_length=120)
    email: str = Field(default="", max_length=254)
    website: str | None = Field(default=None, max_length=300)
    notes: str = Field(default="", max_length=2000)
    source_note: str = Field(default="", max_length=200)
    phone: str = Field(default="", max_length=40)

    _phone = field_validator("phone")(normalize_phone)


class PhoneIn(BaseModel):
    phone: str = Field(default="", max_length=40)

    _phone = field_validator("phone")(normalize_phone)


class Mapping(BaseModel):
    company_name: str
    country: str | None = None
    contact_name: str | None = None
    email: str | None = None
    website: str | None = None
    notes: str | None = None
    phone: str | None = None


class ImportIn(BaseModel):
    file_id: str
    mapping: Mapping
    source_note: str = Field(default="", max_length=200)


class StatusIn(BaseModel):
    status: str
    # required when status == "won": what the producer says the deal was worth (self-reported, never converted)
    deal_value: float | None = Field(default=None, gt=0, le=1_000_000_000, allow_inf_nan=False)
    deal_currency: Literal["EUR", "USD", "TRY"] | None = None


class LoyalIn(BaseModel):
    loyal: bool


BUYER_TYPES = ["importer", "distributor", "wholesaler", "retailer"]


class DiscoverIn(BaseModel):
    product_id: str
    country: CountryCode
    country_name: str = Field(min_length=1, max_length=60)
    buyer_type: Literal[*BUYER_TYPES]  # type: ignore[valid-type]
    previous_job_id: str | None = None  # "find more": skip what that search showed

    @field_validator("country_name", mode="before")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v


class AcceptIn(BaseModel):
    indexes: list[int] = Field(min_length=1, max_length=20)


class QueriesOut(BaseModel):
    queries: list[Annotated[str, Field(max_length=120)]] = Field(min_length=1, max_length=3)


class Judged(BaseModel):
    url: str
    company_name: str = Field(max_length=200)
    is_buyer: bool
    buyer_type: Literal[*BUYER_TYPES, "manufacturer", "other"]  # type: ignore[valid-type]
    fit_reason: str = Field(max_length=300)
    evidence: str = Field(max_length=300)
    fit: int | None = Field(default=None, ge=1, le=5)  # AI estimate from the page, shown as "tahmini"; none = no badge


class QualifyOut(BaseModel):
    candidates: list[Judged]


class PitchIn(BaseModel):
    product_id: str


class PitchOut(BaseModel):
    headline: str = Field(max_length=90)
    points: list[Annotated[str, Field(max_length=160)]] = Field(min_length=2, max_length=4)
    why_you: str = Field(default="", max_length=300)
