import json

from app.services.llm_service import LLMError

CARD = "Hans Weber, Einkauf\nMüller Feinkost GmbH, Hamburg\nhans.weber@mueller-feinkost.de\nwww.mueller-feinkost.de"


async def test_lead_draft_from_a_pasted_business_card(producer, fake_llm):
    p = await producer("Ali")
    fake_llm.responses = [json.dumps({"company_name": "Müller Feinkost GmbH", "country": "de", "contact_name": "Hans Weber",
                                      "email": "hans.weber@mueller-feinkost.de", "website": "www.mueller-feinkost.de",
                                      "notes": "Hamburg, satın alma"})]
    r = await p["client"].post("/api/drafts/lead", json={"text": CARD})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["source"] == "llm" and d["draft"]["country"] == "DE" and d["draft"]["email"] == "hans.weber@mueller-feinkost.de"
    assert CARD in fake_llm.prompts[0] and "do not invent" in fake_llm.prompts[0]
    assert await p["client"].get("/api/leads") and (await p["client"].get("/api/leads")).json() == []  # nothing saved


async def test_lead_draft_drops_an_email_that_is_not_in_the_text(producer, fake_llm):
    p = await producer("Ali")
    fake_llm.responses = [json.dumps({"company_name": "Müller", "country": "Germany", "email": "info@mueller.de"})]
    d = (await p["client"].post("/api/drafts/lead", json={"text": "Müller GmbH, fuarda tanıştık"})).json()["draft"]
    assert d["email"] is None and d["country"] is None


async def test_money_draft_from_a_sentence(producer, fake_llm):
    p = await producer("Ali")
    fake_llm.responses = [json.dumps({"kind": "receivable", "counterparty": "Müller GmbH", "amount": 12500, "currency": "eur",
                                      "due_date": "2027-01-15", "issue_date": "15.12.2026", "invoice_no": None,
                                      "description": "Fıstık sevkiyatı", "category": "tax"})]
    r = await p["client"].post("/api/drafts/money_item", json={"text": "Müller GmbH 12.500 euro 15 Ocak'ta ödeyecek"})
    d = r.json()["draft"]
    assert d["kind"] == "receivable" and d["amount"] == 12500 and d["currency"] == "EUR" and d["due_date"] == "2027-01-15"
    assert d["issue_date"] is None  # not an ISO date: dropped, not guessed
    assert "today is 20" in fake_llm.prompts[0]


async def test_failure_and_access(producer, fake_llm, client):
    p = await producer("Ali")
    fake_llm.responses = [LLMError("down")] * 3
    r = await p["client"].post("/api/drafts/money_item", json={"text": "Kira 40.000 TL ayın 5'i"})
    assert r.status_code == 200 and r.json()["source"] == "template" and r.json()["draft"]["amount"] is None
    assert (await p["client"].post("/api/drafts/other", json={"text": "hello there"})).status_code in (404, 405)
    assert (await client.post("/api/drafts/lead", json={"text": CARD})).status_code == 401
