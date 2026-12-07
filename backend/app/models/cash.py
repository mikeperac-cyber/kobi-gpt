from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field

Currency = Literal["TRY", "EUR", "USD"]
Amount = Annotated[float, Field(gt=0, le=1_000_000_000, allow_inf_nan=False)]
Category = Literal["supplier", "tax", "sgk", "loan", "rent", "energy", "other"]


class MoneyItemIn(BaseModel):
    kind: Literal["receivable", "payable"]
    counterparty: str = Field(min_length=1, max_length=200)
    amount: Amount
    currency: Currency
    due_date: date
    issue_date: date | None = None
    invoice_no: str | None = Field(default=None, max_length=60)
    description: str = Field(default="", max_length=500)
    category: Category | None = None
    lead_id: str | None = None


class PaymentIn(BaseModel):
    date: date
    amount: Amount


class RecurringIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: Category
    amount: Amount
    currency: Currency
    cadence: Literal["monthly", "quarterly", "yearly"]
    day_of_month: int = Field(ge=1, le=31)
    start_date: date
    end_date: date | None = None


class SnapshotIn(BaseModel):
    as_of: date
    amounts: dict[Currency, Annotated[float, Field(ge=-1e9, le=1e9, allow_inf_nan=False)]]


class CancelIn(BaseModel):
    cancelled: bool


class FromQuoteIn(BaseModel):
    due_dates: list[date]


class FromDealIn(BaseModel):
    due_date: date


class ImportMapping(BaseModel):  # CSV/XLSX header per field; the first three are required
    counterparty: str
    amount: str
    due_date: str
    currency: str | None = None
    issue_date: str | None = None
    invoice_no: str | None = None
    description: str | None = None


class ImportIn(BaseModel):
    file_id: str
    kind: Literal["receivable", "payable"]
    mapping: ImportMapping
    default_currency: Currency
