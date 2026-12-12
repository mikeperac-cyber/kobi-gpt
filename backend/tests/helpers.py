def assert_no_floor(obj, path="$"):
    """Fail if a private price key (floor, cost, list price) appears anywhere in a JSON-like structure."""
    from app.core.serialize import PRIVATE_PRICE_KEYS

    if isinstance(obj, dict):
        for k, v in obj.items():
            assert k not in PRIVATE_PRICE_KEYS, f"{k} leaked at {path}"
            assert_no_floor(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            assert_no_floor(v, f"{path}[{i}]")


def load_kb_json(name):
    import json
    from pathlib import Path
    return json.loads((Path(__file__).resolve().parents[1] / "app" / "seed" / "data" / f"{name}.json")
                      .read_text(encoding="utf-8"))


def publishable_site_config(**over) -> dict:
    """A complete stored site_config that passes the pre-publish checklist (one named product)."""
    from app.services.storefront_service import fallback_site_config
    company = {"name": "Bozkurt Gıda", "city": "Gaziantep", "sector": "gida"}
    cfg = fallback_site_config(company, [{"id": "p1", "name_tr": "Antep Fıstığı"}], "b2b", "tr", local_lang="de")
    cfg.local.products[0].name, cfg.en.products[0].name = "Pistazien", "Pistachios"
    data = cfg.model_dump()
    data.update(over)
    return data


def pg_test_url() -> str | None:
    """TEST_DATABASE_URL, or None when unset. Refuses any database not named *_test (tests truncate it)."""
    import os
    from urllib.parse import urlsplit
    url = os.environ.get("TEST_DATABASE_URL")
    if url and not urlsplit(url).path.endswith("_test"):
        raise RuntimeError("TEST_DATABASE_URL must name a database ending in _test")
    return url
