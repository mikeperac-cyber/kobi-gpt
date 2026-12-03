from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

from app.models.lead import BUYER_TYPES

PROFILE_VERSION = 1
Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class ICPSegment(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    countries: list[Annotated[str, Field(pattern=r"^[A-Za-z]{2}$")]] = Field(default_factory=list, max_length=10)
    buyer_type: Literal[*BUYER_TYPES]  # type: ignore[valid-type]
    needs: str = Field(default="", max_length=500)

    @field_validator("countries")
    @classmethod
    def _upper(cls, v: list[str]) -> list[str]:
        return [c.upper() for c in v]


class BusinessProfileIn(BaseModel):
    brand_voice: str = Field(default="", max_length=600)
    icp: list[ICPSegment] = Field(default_factory=list, max_length=5)
    value_propositions: list[Line] = Field(default_factory=list, max_length=5)
    competitive_advantages: list[Line] = Field(default_factory=list, max_length=5)


ProfileDraftOut = BusinessProfileIn  # the LLM schema


class PulseHighlight(BaseModel):
    metric: str
    text: str = Field(max_length=240)


class PulseAction(BaseModel):
    text: str = Field(max_length=240)
    link: str


class PulseOut(BaseModel):
    headline: str = Field(max_length=160)
    highlights: list[PulseHighlight] = Field(default_factory=list, max_length=4)
    actions: list[PulseAction] = Field(default_factory=list, max_length=3)
