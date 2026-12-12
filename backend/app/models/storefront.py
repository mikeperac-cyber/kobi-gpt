from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.markets import MARKETS
from app.models.auth import UiLanguage

INCOTERMS = ("EXW", "FCA", "FOB", "CIF", "DAP")
MissingStr = str | None  # None = no fact available; listed in SiteConfig.missing


class IntakeIn(BaseModel):
    text: str = Field(max_length=4000)
    positioning: Literal["b2b", "b2c"] = "b2b"
    lead_time: str | None = Field(default=None, max_length=200)
    sample_policy: str | None = Field(default=None, max_length=300)
    incoterms: list[Literal["EXW", "FCA", "FOB", "CIF", "DAP"]] = Field(default_factory=list)


class Hero(BaseModel):
    headline: MissingStr = None
    subheadline: MissingStr = None
    cta: MissingStr = None


class About(BaseModel):
    story: MissingStr = None
    city: MissingStr = None
    founded_year: int | None = None
    team_size: int | None = None
    certifications: list[str] = Field(default_factory=list)


class Spec(BaseModel):
    label: str
    value: str


class ProductBlock(BaseModel):
    product_id: str
    name: MissingStr = None
    short: MissingStr = None
    long: MissingStr = None
    specs: list[Spec] = Field(default_factory=list)
    moq: MissingStr = None
    packaging: MissingStr = None
    photos: list[str] = Field(default_factory=list)


class ExportInfo(BaseModel):
    incoterms: list[str] = Field(default_factory=list)
    lead_time: MissingStr = None
    sample_policy: MissingStr = None


class Rfq(BaseModel):
    title: MissingStr = None
    intro: MissingStr = None


class Footer(BaseModel):
    note: MissingStr = None


class Seo(BaseModel):
    title: MissingStr = None
    description: MissingStr = None


class LocalizedContent(BaseModel):
    hero: Hero = Field(default_factory=Hero)
    about: About = Field(default_factory=About)
    products: list[ProductBlock] = Field(default_factory=list)
    why_us: list[str] = Field(default_factory=list, max_length=4)  # fact lines only; <3 => "why_us" in missing
    export_info: ExportInfo = Field(default_factory=ExportInfo)
    rfq: Rfq = Field(default_factory=Rfq)
    footer: Footer = Field(default_factory=Footer)
    seo: Seo = Field(default_factory=Seo)


class SiteConfig(BaseModel):
    local: LocalizedContent | None = None  # the target market's language; None for English-language markets
    local_lang: str | None = None  # ISO 639-1 code of `local`; None exactly when local is None
    en: LocalizedContent
    review: LocalizedContent
    review_language: UiLanguage  # the producer's reading language
    slug_suggestion: str
    template: Literal["industrial", "natural", "textile"]
    missing: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)  # pre-publish checklist; empty = publishable
    positioning: Literal["b2b", "b2c"]

    @model_validator(mode="before")
    @classmethod
    def _legacy_de(cls, v):  # storefronts made before target markets stored German as "de"; never rewritten
        if isinstance(v, dict) and "de" in v and "local" not in v:
            v = {**{k: x for k, x in v.items() if k != "de"}, "local": v["de"], "local_lang": "de"}
        return v

    @field_validator("local_lang")
    @classmethod
    def _market_language(cls, v):  # it goes into the page's <html lang> and date formatting
        if v is not None and v not in MARKETS.values():
            raise ValueError("not a market language")
        return v

    def slots(self) -> list[tuple[str, str, LocalizedContent]]:
        """(slot, language, content) for each buyer language present: local first, then English."""
        return ([("local", self.local_lang or "", self.local)] if self.local else []) + [("en", "en", self.en)]


class ProductAnalysis(BaseModel):
    attributes: list[str] = Field(default_factory=list)
    selling_points: list[str] = Field(default_factory=list)
    quality_signals: list[str] = Field(default_factory=list)
    buyer_types: list[str] = Field(default_factory=list)


class MarketAdaptation(BaseModel):
    key_messages_local: list[str] = Field(default_factory=list)
    avoid: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _legacy_de(cls, v):  # cached adaptations from before target markets
        if isinstance(v, dict) and "key_messages_de" in v and "key_messages_local" not in v:
            v = {**v, "key_messages_local": v["key_messages_de"]}
        return v


class SiteConfigIn(BaseModel):
    site_config: SiteConfig
    slug: str = Field(min_length=1, max_length=60)
    template: Literal["industrial", "natural", "textile"]


SECTIONS = ("hero", "about", "products", "why_us", "export_info", "rfq", "footer", "seo")


class RegenIn(BaseModel):
    section: Literal["hero", "about", "products", "why_us", "export_info", "rfq", "footer", "seo"]
    lang: Literal["local", "en"]  # the storefront slot to rewrite
    instruction: str | None = Field(default=None, max_length=200)
