import pytest

from app.core.config import get_settings
from app.services import lead_search_service as ls


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    get_settings.cache_clear()


def test_domain_of():
    assert ls.domain_of("https://WWW.Nuss-Import.de/kontakt?x=1") == "nuss-import.de"
    assert ls.domain_of("not a url") == ""


def test_excluded():
    assert ls.excluded("de.linkedin.com") and ls.excluded("europages.de") and ls.excluded("fistik.com.tr")
    assert not ls.excluded("nuss-import.de")


def test_role_emails_keeps_only_business_addresses():
    text = ("Kontakt: info@nuss-import.de, Einkauf: einkauf@shop.nuss-import.de, "
            "Inhaber: max.mustermann@nuss-import.de, privat inhaber@gmail.com, sales2@other.com")
    assert ls.role_emails(text, "nuss-import.de") == ["info@nuss-import.de", "einkauf@shop.nuss-import.de"]


async def test_search_merges_dedupes_and_filters(db, key, monkeypatch):
    calls = []
    replies = [
        {"results": [
            {"url": "https://www.nuss-import.de/a", "title": "Nuss", "content": "c" * 600, "raw_content": "raw"},
            {"url": "https://de.linkedin.com/company/x", "content": "x"},
        ]},
        {"results": [
            {"url": "https://nuss-import.de/b", "content": "dup"},
            {"url": "https://dryfruit.nl/", "content": "dry"},
        ]},
    ]

    async def fake_post(path, body, timeout=20):
        calls.append((path, body))
        return replies[len(calls) - 1]

    monkeypatch.setattr(ls, "_post", fake_post)
    out = await ls.search(["q1", "q2"], company_id="c")
    assert [r["domain"] for r in out] == ["nuss-import.de", "dryfruit.nl"]
    assert len(out[0]["snippet"]) == 500 and out[0]["text"] == "raw" and out[1]["text"] == "dry"
    assert calls[0][1]["exclude_domains"] == list(ls.EXCLUDED_DOMAINS)
    assert await db.agent_runs.count_documents({"type": "lead_search"}) == 1


async def test_search_without_key_raises_and_is_logged(db, monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "")
    get_settings.cache_clear()
    for call, run_type in ((ls.search(["x"], company_id="c"), "lead_search"),
                           (ls.extract(["https://a.de"], company_id="c"), "lead_extract")):
        with pytest.raises(ls.SearchError):
            await call
        run = await db.agent_runs.find_one({"type": run_type})
        assert run["status"] == "error" and "TAVILY_API_KEY is not configured" in run["error"]
    get_settings.cache_clear()


async def test_search_all_queries_failed_raises(db, key, monkeypatch):
    async def boom(path, body, timeout=20):
        raise ls.SearchError("503")

    monkeypatch.setattr(ls, "_post", boom)
    with pytest.raises(ls.SearchError):
        await ls.search(["a", "b"], company_id="c")
    assert (await db.agent_runs.find_one({"type": "lead_search"}))["status"] == "error"


async def test_extract_batches_and_skips_failed(db, key, monkeypatch):
    urls = [f"https://s{i}.example.com" for i in range(25)]
    batches = []

    async def fake_post(path, body, timeout=20):
        batches.append(body["urls"])
        return {
            "results": [{"url": u, "raw_content": "t" * 7000} for u in body["urls"] if u != urls[3]],
            "failed_results": [{"url": urls[3]}],
        }

    monkeypatch.setattr(ls, "_post", fake_post)
    out = await ls.extract(urls, company_id="c")
    assert [len(b) for b in batches] == [20, 5]
    assert urls[3] not in out and len(out) == 24 and len(out[urls[0]]) == 6000


async def test_extract_one_batch_fails_other_returned(db, key, monkeypatch):
    urls = [f"https://s{i}.example.com" for i in range(25)]

    async def fake_post(path, body, timeout=20):
        if body["urls"][0] == urls[0]:
            raise ls.SearchError("503")
        return {"results": [{"url": u, "raw_content": "t"} for u in body["urls"]]}

    monkeypatch.setattr(ls, "_post", fake_post)
    assert set(await ls.extract(urls, company_id="c")) == set(urls[20:])

    async def boom(path, body, timeout=20):
        raise ls.SearchError("503")

    monkeypatch.setattr(ls, "_post", boom)
    with pytest.raises(ls.SearchError):
        await ls.extract(urls, company_id="c")


async def test_post_non_dict_json_raises(key, monkeypatch):
    class R:
        status_code, text = 200, "[]"

        def json(self):
            return []

    class C:
        async def post(self, *a, **k):
            return R()

    monkeypatch.setattr(ls, "_client", lambda: C())
    with pytest.raises(ls.SearchError):
        await ls._post("/search", {})


def test_company_phones_needs_a_label():
    assert ls.company_phones("Tel.: +49 (0)40 123 456-0\nTelefax: +49 40 999 99") == ["+49401234560"]
    assert ls.company_phones("Call 040 123 4567 today") == []  # no label, no phone


def test_company_phones_labels_and_normalising():
    text = "Telefon: 0049 89 1234567\nWhatsApp +90 532 111 22 33\nPhone: +1 (212) 555-0100"
    assert ls.company_phones(text) == ["+49891234567", "+905321112233", "+12125550100"]


def test_company_phones_skips_fax_and_ids():
    assert ls.company_phones("Fax: +49 40 1234567  Tel: +49 40 7654321") == ["+49407654321"]
    assert ls.company_phones("Tel: 12345") == []  # under 8 digits
    assert ls.company_phones("USt-IdNr.: DE123456789") == []
