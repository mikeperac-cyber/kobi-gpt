"""Owner-only business numbers: product ledger margins. Never feed these into buyer output or prompts."""
LOW_MARGIN_PCT = 15.0


def margin_pct(price: float | None, cost: float | None) -> float | None:
    if not price or not cost or price <= 0 or cost <= 0:
        return None
    return round(100 * (price - cost) / price, 1)


def ledger_row(p: dict) -> dict:
    cost, lst, floor = p.get("unit_cost"), p.get("list_price"), p.get("price_floor")
    return {"id": str(p["_id"]), "name_tr": p["name_tr"], "unit": p.get("unit"), "moq": p.get("moq"),
            "currency": p.get("price_floor_currency", "EUR"), "unit_cost": cost, "list_price": lst,
            "price_floor": floor, "margin_pct": margin_pct(lst, cost), "floor_margin_pct": margin_pct(floor, cost),
            "below_floor": bool(lst and floor and lst < floor)}
