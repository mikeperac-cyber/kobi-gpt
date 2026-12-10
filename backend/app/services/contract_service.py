"""Contract drafter: legal text only from fixed, versioned templates; records fill the fields; a deterministic check gates the PDF."""
import json
from functools import lru_cache
from pathlib import Path

_FILE = Path(__file__).resolve().parent.parent / "seed" / "data" / "contract_templates.json"


@lru_cache
def _data() -> dict:
    return json.loads(_FILE.read_text(encoding="utf-8"))


def load_templates() -> dict[str, dict]:
    """Latest version of each template, keyed by kind."""
    out: dict[str, dict] = {}
    for t in _data()["templates"]:
        if t["kind"] not in out or t["version"] > out[t["kind"]]["version"]:
            out[t["kind"]] = t
    return out


def load_choices() -> dict[str, dict]:
    return _data()["choices"]


async def review_status(db, kind: str, version: int) -> dict | None:
    return await db.contract_template_reviews.find_one({"_id": f"{kind}:{version}"})
