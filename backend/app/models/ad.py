from typing import Literal

from pydantic import BaseModel, Field

CTAS = ("quote", "catalog", "sample", "visit")


class AdVariant(BaseModel):
    headline: str = Field(min_length=1, max_length=40)
    body: str = Field(min_length=1, max_length=150)
    body_tr: str = Field(default="", max_length=300)
    cta: Literal["quote", "catalog", "sample", "visit"]
    hashtags: list[str] = Field(default_factory=list, max_length=5)


class AdCopyOut(BaseModel):
    variants: list[AdVariant] = Field(min_length=1, max_length=3)
    audience_note: str = Field(default="", max_length=200)
