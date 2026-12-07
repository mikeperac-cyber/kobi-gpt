import json
from datetime import date

from app.core.clock import tr_today
from tests.test_business_profile import wait_job

VALID = json.dumps({"headline": "İyi hafta", "highlights": [], "actions": []})


def next_month_day() -> str:
    t = tr_today()
    y, m = (t.year + 1, 1) if t.month == 12 else (t.year, t.month + 1)
    return date(y, m, 10).isoformat()


async def add_payable(c):
    r = await c.post("/api/cash/items", json={"kind": "payable", "counterparty": "Tedarikçi A.Ş.", "amount": 987654,
                                              "currency": "TRY", "due_date": next_month_day()})
    assert r.status_code == 201, r.text


async def test_pulse_cash_none_without_records(producer):
    c = (await producer("Ali"))["client"]
    assert (await c.get("/api/business/pulse")).json()["cash"] is None


async def test_pulse_get_includes_cash(producer):
    c = (await producer("Ali"))["client"]
    await add_payable(c)
    cash = (await c.get("/api/business/pulse")).json()["cash"]
    assert cash["next_month_net"] == {"TRY": -987654.0}
    assert cash["next_month_net_try"] == -987654.0
    assert cash["overdue_receivables"] == {} and cash["short_cash_month"] is None
    assert cash["has_snapshot"] is False  # no shortfall month can be known without cash on hand


async def test_pulse_has_snapshot_true_with_cash_on_hand(producer):
    c = (await producer("Ali"))["client"]
    await add_payable(c)
    r = await c.put("/api/cash/snapshot", json={"as_of": tr_today().isoformat(), "amounts": {"TRY": 1}})
    assert r.status_code == 200
    cash = (await c.get("/api/business/pulse")).json()["cash"]
    assert cash["has_snapshot"] is True and cash["short_cash_month"] is not None


async def test_cash_never_in_pulse_prompt(producer, fake_llm):
    c = (await producer("Ali"))["client"]
    await add_payable(c)
    fake_llm.responses = [VALID]
    job = await wait_job(c, (await c.post("/api/business/pulse")).json()["job_id"])
    assert job["status"] == "done" and fake_llm.prompts
    assert "987654" not in "".join(fake_llm.prompts)
