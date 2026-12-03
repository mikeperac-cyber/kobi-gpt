from datetime import date, datetime
from typing import Any

from bson import ObjectId


def to_json(value: Any) -> Any:
    """Mongo doc -> JSON-safe: `_id` becomes `id`, ObjectId/datetime become str."""
    if isinstance(value, dict):
        return {("id" if k == "_id" else k): to_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [to_json(v) for v in value]
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


PRIVATE_PRICE_KEYS = ("price_floor", "unit_cost", "list_price")


def private_prices(products: list[dict]) -> list[float]:
    """Every private price of the products: what generated buyer-facing text must never contain."""
    return [p[k] for p in products for k in PRIVATE_PRICE_KEYS if p.get(k)]


def public_product(doc: dict) -> dict:
    """Buyer/LLM-safe product: the private floor, cost and list price are dropped."""
    return to_json({k: v for k, v in doc.items() if k not in PRIVATE_PRICE_KEYS and not k.startswith("price_floor")})


def owner_product(doc: dict) -> dict:
    return to_json(doc)
