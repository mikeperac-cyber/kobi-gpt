from pydantic import BaseModel, Field


class AdviceItem(BaseModel):
    code: str = Field(max_length=40)
    text: str = Field(min_length=1, max_length=300)


class AdviceOut(BaseModel):
    items: list[AdviceItem] = Field(default_factory=list, max_length=6)
    ask_accountant: list[str] = Field(default_factory=list, max_length=3)
