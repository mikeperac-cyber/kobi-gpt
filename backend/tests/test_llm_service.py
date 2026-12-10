import pytest

from app.core.config import get_settings
from app.models.admin import PingOut
from app.services.llm_service import (
    LLMInvalidOutput,
    LLMNotConfigured,
    LLMTimeout,
    generate_json,
    generate_text,
    render_prompt,
    set_provider,
)


async def test_generate_json_retries_then_succeeds(db, fake_llm):
    fake_llm.responses = ["not json", '{"ok": true, "echo": "x"}']
    out = await generate_json("admin_ping", {}, PingOut, run_type="test", company_id=None)
    assert out.ok and len(fake_llm.prompts) == 2
    assert "not json" not in fake_llm.prompts[0]
    assert "previous reply was not valid" in fake_llm.prompts[1] and "Error:" in fake_llm.prompts[1]
    run = await db.agent_runs.find_one({"type": "test"})
    assert run["status"] == "ok" and run["duration_ms"] >= 0
    assert run["input_summary"].startswith("admin_ping")


async def test_generate_json_strips_fences(db, fake_llm):
    fake_llm.responses = ['```json\n{"ok": true, "echo": "x"}\n```']
    assert (await generate_json("admin_ping", {}, PingOut, run_type="t", company_id=None)).echo == "x"


async def test_generate_json_gives_up_after_two_retries(db, fake_llm):
    fake_llm.responses = ["x", "y", "z"]
    with pytest.raises(LLMInvalidOutput):
        await generate_json("admin_ping", {}, PingOut, run_type="test", company_id=None)
    assert len(fake_llm.prompts) == 3
    run = await db.agent_runs.find_one({"type": "test"})
    assert run["status"] == "error" and run["output"] == "z"


async def test_provider_error_is_logged_and_raised(db, fake_llm):
    fake_llm.responses = [LLMTimeout("slow")]
    with pytest.raises(LLMTimeout):
        await generate_text("admin_ping", {}, run_type="test", company_id="c1")
    run = await db.agent_runs.find_one({"type": "test"})
    assert run["status"] == "error" and run["company_id"] == "c1" and "slow" in run["error"]


async def test_output_truncated_in_log(db, fake_llm):
    fake_llm.responses = ["a" * 9000]
    await generate_text("admin_ping", {}, run_type="test", company_id=None)
    assert len((await db.agent_runs.find_one({"type": "test"}))["output"]) <= 4000


async def test_no_key_raises_typed_error(db, monkeypatch):
    set_provider(None)
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    get_settings.cache_clear()
    with pytest.raises(LLMNotConfigured):
        await generate_text("admin_ping", {}, run_type="test", company_id=None)


def test_render_prompt_rejects_price_floor():
    with pytest.raises(ValueError):
        render_prompt("admin_ping", {"product": {"name": "x", "price_floor": 5}})
    with pytest.raises(ValueError):
        render_prompt("admin_ping", {"items": [{"a": {"price_floor": 5}}]})


async def test_admin_llm_test_endpoint(admin_client, fake_llm):
    fake_llm.responses = ['{"ok": true, "echo": "pong"}']
    r = await admin_client.post("/api/admin/llm-test")
    assert r.json() == {"ok": True, "echo": "pong"}


# ---- provider HTTP mapping (httpx.MockTransport, no network) ----
import json as _json

import httpx

from app.services import llm_service as svc
from app.services.llm_service import LLMProviderError

PNG = bytes([137]) + b"PNG" + bytes(20)


def _mock(monkeypatch, handler):
    """Inject the shared client with a mock transport; no backoff sleeps. Returns the call counter."""
    calls = []

    def counted(req):
        calls.append(req)
        return handler(req)
    monkeypatch.setattr(svc, "_http", httpx.AsyncClient(transport=httpx.MockTransport(counted)))
    monkeypatch.setattr(svc, "_BACKOFF", (0, 0))
    return calls


def _providers():
    return [svc.AnthropicProvider("k", "m"), svc.OpenAIProvider("k", "m"), svc.GeminiProvider("k", "m")]


@pytest.mark.parametrize("prov", _providers(), ids=lambda p: type(p).__name__)
async def test_timeout_maps(monkeypatch, prov):
    def h(req):
        raise httpx.ReadTimeout("slow", request=req)

    _mock(monkeypatch, h)
    with pytest.raises(LLMTimeout):
        await prov.complete("p", [], 1, False)


@pytest.mark.parametrize("prov", _providers(), ids=lambda p: type(p).__name__)
@pytest.mark.parametrize(
    "resp",
    [
        httpx.Response(500, text="boom"),
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json={}),
        httpx.Response(200, json={"candidates": [{"finishReason": "SAFETY", "content": {}}], "choices": [], "content": None}),
    ],
    ids=["500", "non-json", "empty-obj", "no-parts"],
)
async def test_bad_responses_map_to_provider_error(monkeypatch, prov, resp):
    _mock(monkeypatch, lambda req: resp)
    with pytest.raises(LLMProviderError):
        await prov.complete("p", [], 1, False)


async def test_request_shapes(monkeypatch):
    seen = {}

    def h(req):
        seen[req.url.host] = (dict(req.headers), _json.loads(req.content))
        host = req.url.host
        if "anthropic" in host:
            return httpx.Response(200, json={"content": [{"type": "text", "text": "a"}]})
        if "openai" in host:
            return httpx.Response(200, json={"choices": [{"message": {"content": "o"}}]})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "g"}]}}]})

    _mock(monkeypatch, h)
    a, o, g = _providers()
    assert [await a.complete("p", [PNG], 1, True), await o.complete("p", [PNG], 1, True), await g.complete("p", [PNG], 1, True)] == ["a", "o", "g"]
    ah, ab = seen["api.anthropic.com"]
    assert ah["x-api-key"] == "k" and ah["anthropic-version"] == "2023-06-01"
    assert ab["messages"][0]["content"][0]["type"] == "image"
    assert ab["messages"][0]["content"][0]["source"]["media_type"] == "image/png"
    oh, ob = seen["api.openai.com"]
    assert oh["authorization"] == "Bearer k" and ob["response_format"] == {"type": "json_object"}
    assert ob["messages"][0]["content"][0]["image_url"]["url"].startswith("data:image/png;base64,")
    gh, gb = seen["generativelanguage.googleapis.com"]
    assert gh["x-goog-api-key"] == "k" and "inline_data" in gb["contents"][0]["parts"][0]
    assert gb["generationConfig"]["responseMimeType"] == "application/json"


async def test_log_failure_does_not_mask_result(db, fake_llm, monkeypatch):
    class Boom:
        async def insert_one(self, *a, **k):
            raise RuntimeError("mongo down")

    class StubDb:
        agent_runs = Boom()

    monkeypatch.setattr(svc, "get_db", lambda: StubDb())
    fake_llm.responses = ["fine"]
    assert await generate_text("admin_ping", {}, run_type="t", company_id=None) == "fine"
    fake_llm.responses = [LLMTimeout("slow")]
    with pytest.raises(LLMTimeout):
        await generate_text("admin_ping", {}, run_type="t", company_id=None)


@pytest.mark.parametrize("prov,ok,cut", [
    (svc.AnthropicProvider("k", "m"), {"content": [{"type": "text", "text": "a"}], "stop_reason": "end_turn"},
     {"content": [{"type": "text", "text": "{\"a\""}], "stop_reason": "max_tokens"}),
    (svc.OpenAIProvider("k", "m"), {"choices": [{"message": {"content": "a"}, "finish_reason": "stop"}]},
     {"choices": [{"message": {"content": "{\"a\""}, "finish_reason": "length"}]}),
    (svc.GeminiProvider("k", "m"), {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "a"}]}}]},
     {"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": "{\"a\""}]}}]}),
], ids=["anthropic", "openai", "gemini"])
async def test_stop_reason_logged_and_truncation_is_invalid_output(db, monkeypatch, prov, ok, cut):
    cur = {"r": ok}
    _mock(monkeypatch, lambda req: httpx.Response(200, json=cur["r"]))
    svc.set_provider(prov)
    try:
        await generate_text("admin_ping", {}, run_type="ok", company_id=None)
        assert (await db.agent_runs.find_one({"type": "ok"}))["stop_reason"] in {"end_turn", "stop", "STOP"}
        cur["r"] = cut
        with pytest.raises(LLMInvalidOutput):
            await generate_text("admin_ping", {}, run_type="cut", company_id=None)
        run = await db.agent_runs.find_one({"type": "cut"})
        assert run["status"] == "error" and run["stop_reason"] in {"max_tokens", "length", "MAX_TOKENS"}
    finally:
        svc.set_provider(None)


async def test_anthropic_max_tokens_is_16000(monkeypatch):
    seen = {}

    def h(req):
        seen.update(_json.loads(req.content))
        return httpx.Response(200, json={"content": [{"type": "text", "text": "a"}]})

    _mock(monkeypatch, h)
    await svc.AnthropicProvider("k", "m").complete("p", [], 1, True)
    assert seen["max_tokens"] == 16000



@pytest.mark.parametrize("base", ["https://api.tokenlab.amd.com/v1", "", " 'https://api.tokenlab.amd.com/v1/' ",
                                  "https://api.tokenlab.amd.com/v1/chat/completions"])
async def test_openai_base_url_points_at_compatible_api(monkeypatch, base):
    urls = []

    def h(req):
        urls.append(str(req.url))
        return httpx.Response(200, json={"choices": [{"message": {"content": "o"}}]})

    _mock(monkeypatch, h)
    monkeypatch.setattr(get_settings(), "openai_base_url", base)
    assert await svc.OpenAIProvider("k", "m").complete("p", [], 1, True) == "o"
    assert urls == ["https://api.openai.com/v1/chat/completions" if not base else "https://api.tokenlab.amd.com/v1/chat/completions"]

# ---- shared client + bounded retries ----
URL = "https://api.example.test/v1"


def _seq(*resps):
    it = iter(resps)

    def h(req):
        r = next(it)
        if isinstance(r, Exception):
            raise r
        return r
    return h


async def test_retry_503_then_ok(monkeypatch):
    calls = _mock(monkeypatch, _seq(httpx.Response(503, text="busy"), httpx.Response(200, json={"ok": 1})))
    assert await svc._post(URL, {}, {}, 1) == {"ok": 1}
    assert len(calls) == 2


async def test_429_every_time_stops_after_three(monkeypatch):
    calls = _mock(monkeypatch, lambda req: httpx.Response(429, text="slow down"))
    with pytest.raises(LLMProviderError):
        await svc._post(URL, {}, {}, 1)
    assert len(calls) == 3


async def test_400_not_retried(monkeypatch):
    calls = _mock(monkeypatch, lambda req: httpx.Response(400, text="bad"))
    with pytest.raises(LLMProviderError):
        await svc._post(URL, {}, {}, 1)
    assert len(calls) == 1


async def test_read_timeout_not_retried(monkeypatch):
    def h(req):
        raise httpx.ReadTimeout("slow", request=req)
    calls = _mock(monkeypatch, h)
    with pytest.raises(LLMTimeout):
        await svc._post(URL, {}, {}, 1)
    assert len(calls) == 1


async def test_connect_error_retried(monkeypatch):
    req = httpx.Request("POST", URL)
    calls = _mock(monkeypatch, _seq(httpx.ConnectError("down", request=req), httpx.Response(200, json={"ok": 2})))
    assert await svc._post(URL, {}, {}, 1) == {"ok": 2}
    assert len(calls) == 2


async def test_client_is_reused(monkeypatch):
    monkeypatch.setattr(svc, "_http", None)
    a = svc._client()
    assert svc._client() is a
    await svc.aclose()
    assert svc._http is None


def test_every_prompt_ends_with_the_turkish_style():
    from app.services.llm_service import PROMPTS, render_prompt
    out = render_prompt("admin_ping", {})
    assert out.rstrip().endswith((PROMPTS / "style" / "turkish.md").read_text(encoding="utf-8").rstrip())
    assert "tanıtım e-postası" in out and "alıcı adayı" in out


def test_light_model_falls_back_to_main(monkeypatch):
    from app.services import llm_service
    monkeypatch.setenv("LLM_MODEL", "big")
    monkeypatch.setenv("LLM_MODEL_LIGHT", "")
    get_settings.cache_clear()
    assert llm_service._model(True) == "big" and llm_service._model(False) == "big"


def test_light_model_used_only_when_asked(monkeypatch):
    from app.services import llm_service
    monkeypatch.setenv("LLM_MODEL", "big")
    monkeypatch.setenv("LLM_MODEL_LIGHT", "small")
    get_settings.cache_clear()
    assert llm_service._model(True) == "small" and llm_service._model(False) == "big"


async def test_generate_json_light_builds_light_provider(db, monkeypatch):
    from app.services import llm_service
    built = []

    class Rec:
        def __init__(self, key, model):
            built.append(model)

        async def complete(self, prompt, images, timeout, json_mode):
            return '{"ok": true, "echo": "x"}'

    set_provider(None)
    monkeypatch.setitem(llm_service._PROVIDERS, "anthropic", Rec)
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setenv("LLM_MODEL", "big")
    monkeypatch.setenv("LLM_MODEL_LIGHT", "small")
    get_settings.cache_clear()
    await generate_json("admin_ping", {}, PingOut, run_type="test", company_id=None, light=True)
    await generate_json("admin_ping", {}, PingOut, run_type="test", company_id=None)
    assert built == ["small", "big"]


def _chain(monkeypatch, fallback, fail=(), slow=(), gemini_key="g"):
    """Main provider anthropic/big plus LLM_FALLBACK; models in `fail` refuse, models in `slow` time out."""
    from app.services import llm_service
    from app.services.llm_service import LLMProviderError
    calls = []

    def make(name):
        class Rec:
            def __init__(self, key, model):
                self.key, self.model = key, model

            async def complete(self, prompt, images, timeout, json_mode):
                calls.append((name, self.key, self.model))
                if self.model in fail:
                    raise LLMProviderError("401: key revoked")
                if self.model in slow:
                    raise LLMTimeout("timeout")
                return '{"ok": true, "echo": "' + self.model + '"}'
        return Rec

    set_provider(None)
    monkeypatch.setitem(llm_service._PROVIDERS, "anthropic", make("anthropic"))
    monkeypatch.setitem(llm_service._PROVIDERS, "gemini", make("gemini"))
    for k, v in {"LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": "a", "GEMINI_API_KEY": gemini_key,
                 "LLM_MODEL": "big", "LLM_MODEL_LIGHT": "", "LLM_FALLBACK": fallback}.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    return calls


async def test_fallback_model_answers_when_main_fails(db, monkeypatch):
    calls = _chain(monkeypatch, "backup", fail={"big"})
    out = await generate_json("admin_ping", {}, PingOut, run_type="test", company_id=None)
    assert out.echo == "backup"
    assert calls == [("anthropic", "a", "big"), ("anthropic", "a", "backup")]


async def test_fallback_can_use_another_provider_and_its_key(db, monkeypatch):
    calls = _chain(monkeypatch, "gemini:flash", fail={"big"})
    out = await generate_json("admin_ping", {}, PingOut, run_type="test", company_id=None)
    assert out.echo == "flash" and calls[-1] == ("gemini", "g", "flash")


async def test_fallback_without_key_is_skipped(db, monkeypatch):
    calls = _chain(monkeypatch, "gemini:flash, backup", fail={"big"}, gemini_key="")
    out = await generate_json("admin_ping", {}, PingOut, run_type="test", company_id=None)
    assert out.echo == "backup" and all(c[0] == "anthropic" for c in calls)


async def test_last_error_raised_when_every_model_fails(db, monkeypatch):
    from app.services.llm_service import LLMProviderError
    _chain(monkeypatch, "backup", fail={"big", "backup"})
    with pytest.raises(LLMProviderError):
        await generate_json("admin_ping", {}, PingOut, run_type="test", company_id=None)


async def test_timeout_does_not_fall_back(db, monkeypatch):
    calls = _chain(monkeypatch, "backup", slow={"big"})
    with pytest.raises(LLMTimeout):
        await generate_json("admin_ping", {}, PingOut, run_type="test", company_id=None)
    assert [c[2] for c in calls] == ["big"]


async def test_fallback_used_when_main_key_missing(db, monkeypatch):
    calls = _chain(monkeypatch, "gemini:flash")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    get_settings.cache_clear()
    out = await generate_json("admin_ping", {}, PingOut, run_type="test", company_id=None)
    assert out.echo == "flash" and [c[0] for c in calls] == ["gemini"]
