import io
import json
from asyncio import sleep

from PIL import Image

from app.services.llm_service import LLMError

VAR = {"headline": "Pistazien aus Gaziantep", "body": "Direkt vom Hersteller.", "body_tr": "Üreticiden.", "cta": "quote",
       "hashtags": ["#Pistazien"]}
COPY = json.dumps({"variants": [VAR, {**VAR, "headline": "Geröstete Pistazien"}, {**VAR, "cta": "sample"}],
                   "audience_note": "Gıda ithalatçıları ve kuruyemiş toptancıları"})


async def wait_job(c, job_id):
    for _ in range(200):
        job = (await c.get(f"/api/jobs/{job_id}")).json()
        if job["status"] != "running":
            return job
        await sleep(0.02)
    raise AssertionError("job did not finish")


async def _make(p, fake_llm, response=COPY):
    fake_llm.responses = [response] if not isinstance(response, list) else response
    r = await p["client"].post("/api/ads", json={"product_id": p["product"]["id"], "country": "DE"})
    assert r.status_code == 200, r.text
    job = await wait_job(p["client"], r.json()["job_id"])
    return job["result"]["ad"]


async def test_generate_ad_job_charges_two_credits(producer, fake_llm):
    p = await producer("Ali")
    ad = await _make(p, fake_llm)
    assert len(ad["variants"]) == 3 and ad["language"] == "de" and ad["source"] == "llm"
    assert ad["variants"][0]["hashtags"] == ["Pistazien"]
    assert "price_floor" not in fake_llm.prompts[0]
    assert (await p["client"].get("/api/billing")).json()["balance"] == 58


async def test_llm_failure_gives_template_and_no_charge(producer, fake_llm):
    p = await producer("Ali")
    ad = await _make(p, fake_llm, [LLMError("down")] * 3)
    assert ad["source"] == "template" and len(ad["variants"]) == 1
    assert (await p["client"].get("/api/billing")).json()["balance"] == 60


async def test_all_variants_dropped_by_number_check_gives_template(producer, fake_llm):
    p = await producer("Ali")
    bad = json.dumps({"variants": [{**VAR, "headline": "%50 indirim"}], "audience_note": ""})
    ad = await _make(p, fake_llm, bad)
    assert ad["source"] == "template"


async def test_image_png_and_variant_index_out_of_range_404(producer, fake_llm):
    p = await producer("Ali")
    ad = await _make(p, fake_llm)
    r = await p["client"].get(f"/api/ads/{ad['id']}/image", params={"variant": 1, "format": "landscape"})
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert Image.open(io.BytesIO(r.content)).size == (1200, 628)
    assert 'filename="ad-landscape.png"' in r.headers["content-disposition"]
    assert (await p["client"].get(f"/api/ads/{ad['id']}/image", params={"variant": 3})).status_code == 404
    assert (await p["client"].get(f"/api/ads/{ad['id']}/image", params={"format": "poster"})).status_code == 422


async def test_patch_rejects_long_headline_422(producer, fake_llm):
    p = await producer("Ali")
    ad = await _make(p, fake_llm)
    r = await p["client"].patch(f"/api/ads/{ad['id']}", json={"variants": [{**VAR, "headline": "x" * 41}]})
    assert r.status_code == 422
    r = await p["client"].patch(f"/api/ads/{ad['id']}", json={"variants": [{**VAR, "body": "Ab 100 kg", "hashtags": ["a b", "#c"]}]})
    assert r.status_code == 200 and r.json()["variants"][0]["body"] == "Ab 100 kg" and r.json()["variants"][0]["hashtags"] == ["ab", "c"]
    assert (await p["client"].get(f"/api/ads/{ad['id']}")).json()["variants"][0]["body"] == "Ab 100 kg"


async def test_list_and_delete(producer, fake_llm):
    p = await producer("Ali")
    ad = await _make(p, fake_llm)
    assert [a["id"] for a in (await p["client"].get("/api/ads")).json()] == [ad["id"]]
    assert (await p["client"].delete(f"/api/ads/{ad['id']}")).status_code == 204
    assert (await p["client"].get("/api/ads")).json() == []


async def test_other_company_ad_is_404(producer, fake_llm):
    a, b = await producer("Aaa"), await producer("Bbb")
    ad = await _make(a, fake_llm)
    assert (await b["client"].get(f"/api/ads/{ad['id']}")).status_code == 404
    assert (await b["client"].post("/api/ads", json={"product_id": a["product"]["id"], "country": "DE"})).status_code == 404


async def test_out_of_credits_refused_before_job(producer, fake_llm, db):
    p = await producer("Ali")
    await db.companies.update_one({}, {"$set": {"billing.extra_credits": 0}})
    from app.services import billing_service
    await billing_service.account(p["company"]["id"])
    await db.companies.update_one({}, {"$set": {"billing.extra_credits": 0}})
    r = await p["client"].post("/api/ads", json={"product_id": p["product"]["id"], "country": "DE"})
    assert r.status_code == 402 and await db.jobs.count_documents({}) == 0


async def test_delete_account_removes_ads(producer, fake_llm, db):
    p = await producer("Ali")
    await _make(p, fake_llm)
    from app.services.company_data import COMPANY_COLLECTIONS
    assert "ads" in COMPANY_COLLECTIONS


async def test_image_is_drawn_off_the_event_loop(producer, fake_llm, monkeypatch):
    from app.routers import ads
    calls = []

    async def spy(fn, *a, **kw):
        calls.append(fn.__name__)
        return fn(*a, **kw)

    monkeypatch.setattr(ads, "run_in_threadpool", spy, raising=False)
    p = await producer("Ali")
    ad = await _make(p, fake_llm)
    assert (await p["client"].get(f"/api/ads/{ad['id']}/image")).status_code == 200
    assert calls == ["render_ad"]
