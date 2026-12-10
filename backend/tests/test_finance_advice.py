import json
from datetime import timedelta

from app.core.clock import tr_today
from app.models.finance import AdviceItem, AdviceOut
from app.services import finance_service as fs
from app.services.llm_service import LLMError
from tests.test_ads import wait_job

SHORT = {"code": "short_cash", "severity": "high", "numbers": {"month": "2026-12", "amount_try": -12345.67}, "link": "/cash"}
OVERDUE = {"code": "overdue", "severity": "high", "numbers": {"count": 2, "amount_try": 40500.0, "amount_EUR": 1000.0}, "link": "/cash"}


def test_check_advice_drops_invented_numbers():
    out = AdviceOut(items=[AdviceItem(code="short_cash", text="2026-12 ayında 12.345,67 TL açık var. Ödemeleri planlayın."),
                           AdviceItem(code="overdue", text="Yaklaşık 40 bin TL gecikmiş alacak var."),
                           AdviceItem(code="made_up", text="Her şey yolunda.")],
                    ask_accountant=["Kısa vadeli kredi seçeneklerim neler?", "KDV'yi 3 ay erteleyebilir miyim?"])
    checked = fs.check_advice(out, [SHORT, OVERDUE])
    assert [i.code for i in checked.items] == ["short_cash"]
    assert checked.ask_accountant == ["Kısa vadeli kredi seçeneklerim neler?"]


def test_check_advice_drops_investment_words():
    out = AdviceOut(items=[AdviceItem(code="overdue", text="Gecikmiş 2 alacağı tahsil edip döviz fonuna yatırın."),
                           AdviceItem(code="short_cash", text="Hisse satarak açığı kapatın.")],
                    ask_accountant=["Kripto mantıklı mı?", "Telefon faturası gider yazılır mı?"])
    checked = fs.check_advice(out, [SHORT, OVERDUE])
    assert checked.items == [] and checked.ask_accountant == ["Telefon faturası gider yazılır mı?"]


def test_fallback_covers_every_finding_in_both_languages():
    for lang in ("tr", "en"):
        out = fs.fallback_advice([SHORT, OVERDUE], lang)
        assert [i.code for i in out.items] == ["short_cash", "overdue"]
        assert fs.check_advice(out, [SHORT, OVERDUE]).items == out.items  # the template passes its own check


async def _setup(c):
    due = (tr_today() - timedelta(days=5)).isoformat()
    for who in ("Müller GmbH", "Kaya AŞ"):
        r = await c.post("/api/cash/items", json={"kind": "receivable", "counterparty": who, "amount": 1000, "currency": "TRY", "due_date": due})
        assert r.status_code == 201, r.text


def _answer(codes):
    return json.dumps({"items": [{"code": c, "text": "Gecikmiş 2 alacağınızı bu hafta arayın."} for c in codes],
                       "ask_accountant": ["Tahsilat için hangi yolları önerirsiniz?"]})


async def _review(p, fake_llm, responses):
    fake_llm.responses = responses
    r = await p["client"].post("/api/finance/advice")
    assert r.status_code == 200, r.text
    return await wait_job(p["client"], r.json()["job_id"])


async def test_advice_job_charges_three(producer, fake_llm):
    p = await producer("Ali")
    await _setup(p["client"])
    job = await _review(p, fake_llm, [_answer(["overdue"])])
    review = job["result"]["review"]
    assert review["source"] == "llm" and review["advice"]["items"][0]["code"] == "overdue"
    assert (await p["client"].get("/api/billing")).json()["balance"] == 57
    got = (await p["client"].get("/api/finance/advice")).json()
    assert got["review"]["id"] == review["id"] and got["stale"] is False


async def test_llm_failure_gives_template_free(producer, fake_llm):
    p = await producer("Ali")
    await _setup(p["client"])
    job = await _review(p, fake_llm, [LLMError("down")] * 3)
    assert job["result"]["review"]["source"] == "template"
    assert (await p["client"].get("/api/billing")).json()["balance"] == 60


async def test_no_findings_no_charge_no_llm(producer, fake_llm):
    p = await producer("Ali")
    assert (await p["client"].get("/api/finance/advice")).json() == {"review": None, "stale": True}
    job = await _review(p, fake_llm, [])
    assert job["result"] == {"review": None, "empty": True} and fake_llm.prompts == []
    assert (await p["client"].get("/api/billing")).json()["balance"] == 60


async def test_partial_llm_answer_filled_from_template(producer, fake_llm):
    p = await producer("Ali")
    await _setup(p["client"])
    r = await p["client"].put("/api/cash/snapshot", json={"as_of": "2026-01-01", "amounts": {"TRY": 100}})
    assert r.status_code < 300, r.text
    job = await _review(p, fake_llm, [_answer(["overdue"])])
    codes = [i["code"] for i in job["result"]["review"]["advice"]["items"]]
    assert "overdue" in codes and "stale_snapshot" in codes
    assert all(i["text"] for i in job["result"]["review"]["advice"]["items"])
