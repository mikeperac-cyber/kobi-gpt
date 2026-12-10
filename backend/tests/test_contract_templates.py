import re

from app.services import contract_service as cs

CHOICE_PLACEHOLDERS = {"payment_terms_text", "governing_law_text", "forum_text"}


def test_every_clause_has_three_languages_and_known_placeholders():
    tpls = cs.load_templates()
    assert set(tpls) == {"sales_contract", "nda"}
    for kind, t in tpls.items():
        assert set(t["title"]) == {"tr", "en", "de"} and t["draft_note"]
        for c in t["clauses"]:
            assert set(c["title"]) == {"tr", "en", "de"} and set(c["text"]) == {"tr", "en", "de"}, (kind, c["id"])
            for lang, text in c["text"].items():
                unknown = set(re.findall(r"\{(\w+)\}", text)) - set(t["fields"]) - CHOICE_PLACEHOLDERS
                assert not unknown, (kind, c["id"], lang, unknown)
    for group in cs.load_choices().values():
        for option in group.values():
            assert set(option) == {"tr", "en", "de"}


def test_sales_contract_clause_list():
    ids = [c["id"] for c in cs.load_templates()["sales_contract"]["clauses"]]
    assert ids == ["parties", "goods", "price_and_total", "delivery", "payment", "packaging_and_marking", "inspection_and_claims",
                   "force_majeure", "governing_law", "disputes", "entire_agreement", "signatures"]
    assert set(cs.load_choices()) == {"payment_terms", "governing_law", "forum"}


async def test_admin_marks_template_reviewed(admin_client, producer):
    p = await producer("Ali")
    assert (await p["client"].get("/api/admin/contract-templates")).status_code == 403
    v = cs.load_templates()["nda"]["version"]
    rows = {r["kind"]: r for r in (await admin_client.get("/api/admin/contract-templates")).json()}
    assert rows["nda"]["reviewed"] is False
    r = await admin_client.put(f"/api/admin/contract-templates/nda/{v}/review", json={"note": "Av. Demir, 2026-12-10"})
    assert r.status_code == 200, r.text
    rows = {r["kind"]: r for r in (await admin_client.get("/api/admin/contract-templates")).json()}
    assert rows["nda"]["reviewed"] is True and rows["nda"]["note"] == "Av. Demir, 2026-12-10"
    assert (await admin_client.delete(f"/api/admin/contract-templates/nda/{v}/review")).status_code == 204
    rows = {r["kind"]: r for r in (await admin_client.get("/api/admin/contract-templates")).json()}
    assert rows["nda"]["reviewed"] is False


async def test_unknown_kind_404(admin_client):
    assert (await admin_client.put("/api/admin/contract-templates/lease/1/review", json={"note": "x"})).status_code == 404
    assert (await admin_client.put("/api/admin/contract-templates/nda/99/review", json={"note": "x"})).status_code == 404
