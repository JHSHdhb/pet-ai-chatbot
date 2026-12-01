import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from openai import AsyncOpenAI

from backend.providers import (
    DEFAULT_MODEL,
    DEEPSEEK_BASE_URL,
    DeepSeekProvider,
    ProviderFailure,
    UnavailableProvider,
    create_provider,
)
from backend.schemas import ChatRequest, ModelDraft
from backend.triage import triage


VALID_DRAFT = {
    "route": "contact_vet",
    "reason": "Include prescription medicines, over-the-counter products, and supplements on the list.",
    "question": None,
    "source_ids": ["fda_medication_errors"],
}


def fake_result(content=None, *, finish_reason="stop", refusal=None):
    return SimpleNamespace(choices=[SimpleNamespace(
        finish_reason=finish_reason,
        message=SimpleNamespace(content=content, refusal=refusal),
    )])


def fake_client(*, result=None, error=None):
    return SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(
            create=AsyncMock(return_value=result, side_effect=error),
        )),
        close=AsyncMock(),
    )


def test_adapter_requests_json_and_validates_the_returned_fields():
    client = fake_client(result=fake_result(json.dumps(VALID_DRAFT)))
    provider = DeepSeekProvider(client, DEFAULT_MODEL)
    request = ChatRequest(species="dog", message="Fictional case.")
    actual = asyncio.run(provider.generate(request))
    assert actual == ModelDraft.model_validate(VALID_DRAFT)
    arguments = client.chat.completions.create.call_args.kwargs
    assert arguments["model"] == "deepseek-flash"
    assert arguments["response_format"] == {"type": "json_object"}
    assert arguments["max_tokens"] == 1_200
    assert arguments["stream"] is False
    assert arguments["extra_body"] == {"thinking": {"type": "disabled"}}
    assert arguments["messages"][0]["role"] == "system"
    assert "JSON" in arguments["messages"][0]["content"]
    assert json.loads(arguments["messages"][1]["content"]) == request.model_dump()
    asyncio.run(provider.close())
    client.close.assert_awaited_once()


@pytest.mark.parametrize("finish_reason, expected", [
    ("length", "incomplete_response"),
    ("tool_calls", "incomplete_response"),
    ("insufficient_system_resource", "incomplete_response"),
    ("aborted", "incomplete_response"),
    ("content_filter", "model_refusal"),
])
def test_adapter_rejects_nonfinal_content_even_if_it_contains_valid_json(finish_reason, expected):
    result = fake_result(json.dumps(VALID_DRAFT), finish_reason=finish_reason)
    provider = DeepSeekProvider(fake_client(result=result), DEFAULT_MODEL)
    with pytest.raises(ProviderFailure) as error:
        asyncio.run(provider.generate(ChatRequest(species="dog", message="Fictional case.")))
    assert error.value.kind == expected


@pytest.mark.parametrize("content", [
    None,
    "",
    "   \n ",
    "not json",
    '{"route": "contact_vet"',
    "[]",
    json.dumps({**VALID_DRAFT, "route": "safe_at_home"}),
    json.dumps({**VALID_DRAFT, "reason": 123}),
    json.dumps({**VALID_DRAFT, "unexpected": "field"}),
    json.dumps({key: value for key, value in VALID_DRAFT.items() if key != "question"}),
])
def test_adapter_rejects_empty_malformed_or_wrong_schema_json(content):
    provider = DeepSeekProvider(fake_client(result=fake_result(content)), DEFAULT_MODEL)
    with pytest.raises(ProviderFailure) as error:
        asyncio.run(provider.generate(ChatRequest(species="dog", message="Fictional case.")))
    assert error.value.kind == "invalid_model_output"


@pytest.mark.parametrize("result, expected", [
    (SimpleNamespace(choices=[]), "invalid_model_output"),
    (fake_result(json.dumps(VALID_DRAFT), refusal="Refused"), "model_refusal"),
])
def test_adapter_handles_missing_choices_and_explicit_refusal(result, expected):
    provider = DeepSeekProvider(fake_client(result=result), DEFAULT_MODEL)
    with pytest.raises(ProviderFailure) as error:
        asyncio.run(provider.generate(ChatRequest(species="dog", message="Fictional case.")))
    assert error.value.kind == expected


@pytest.mark.parametrize("exception, expected", [
    (TimeoutError("upstream detail"), "provider_timeout"),
    (RuntimeError("upstream private detail"), "provider_error"),
])
def test_adapter_exposes_only_a_failure_category(exception, expected):
    provider = DeepSeekProvider(fake_client(error=exception), DEFAULT_MODEL)
    with pytest.raises(ProviderFailure) as error:
        asyncio.run(provider.generate(ChatRequest(species="dog", message="Fictional case.")))
    assert str(error.value) == expected


def test_adapter_does_not_swallow_cancellation():
    provider = DeepSeekProvider(fake_client(error=asyncio.CancelledError()), DEFAULT_MODEL)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(provider.generate(ChatRequest(species="dog", message="Fictional case.")))


@pytest.mark.parametrize("mode", ["deepseek", "deepseek-ai"])
def test_factory_uses_only_deepseek_credentials_and_host(monkeypatch, mode):
    captured = {}
    client = fake_client()

    def build_client(**kwargs):
        captured.update(kwargs)
        return client

    monkeypatch.setenv("TRIAGE_PROVIDER", mode)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-deepseek-key")
    monkeypatch.setenv("DEEPSEEK_MODEL", "deepseek-v4-pro")
    monkeypatch.setattr("openai.AsyncOpenAI", build_client)
    provider = create_provider()
    assert isinstance(provider, DeepSeekProvider)
    assert provider.name == "deepseek"
    assert provider.model == "deepseek-v4-pro"
    assert captured["base_url"] == "https://api.deepseek.com"
    assert captured["api_key"] == "test-deepseek-key"
    assert captured["max_retries"] == 0
    assert captured["timeout"] == 20.0


def test_missing_deepseek_key_returns_unavailable_provider(monkeypatch):
    monkeypatch.setenv("TRIAGE_PROVIDER", "deepseek")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    provider = create_provider()
    assert isinstance(provider, UnavailableProvider)
    assert provider.name == "deepseek"
    assert provider.kind == "missing_api_key"


def test_real_sdk_serializes_deepseek_request_and_service_resolves_citation():
    seen = []

    def handle(request):
        seen.append(request)
        assert request.url.host == "api.deepseek.com"
        assert request.url.path == "/chat/completions"
        assert request.headers["authorization"] == "Bearer test-deepseek-key"
        payload = json.loads(request.content)
        assert payload["model"] == "deepseek-flash"
        assert payload["response_format"] == {"type": "json_object"}
        assert payload["thinking"] == {"type": "disabled"}
        assert payload["max_tokens"] == 1_200
        assert "max_output_tokens" not in payload
        assert "text_format" not in payload
        return httpx.Response(200, json={
            "id": "synthetic-completion",
            "object": "chat.completion",
            "created": 0,
            "model": "deepseek-flash",
            "choices": [{
                "index": 0,
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": json.dumps(VALID_DRAFT)},
            }],
        })

    async def run():
        client = AsyncOpenAI(
            api_key="test-deepseek-key", base_url=DEEPSEEK_BASE_URL, max_retries=0,
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle)),
        )
        provider = DeepSeekProvider(client, DEFAULT_MODEL)
        try:
            return await triage(ChatRequest(
                species="dog", message="Should supplements go on my medication list?",
            ), provider)
        finally:
            await provider.close()

    result = asyncio.run(run())
    assert len(seen) == 1
    assert result.status_code == 200
    assert result.response.source_ids == ["fda_medication_errors"]
    assert str(result.response.sources[0].url).startswith("https://www.fda.gov/")


@pytest.mark.parametrize("status, expected", [
    (401, "provider_authentication"),
    (402, "provider_balance"),
    (429, "provider_rate_limit"),
    (400, "provider_request_error"),
    (500, "provider_error"),
])
def test_real_sdk_http_failures_return_safe_fallback_without_retries(status, expected):
    calls = 0

    def handle(request):
        nonlocal calls
        calls += 1
        return httpx.Response(status, json={"error": {"message": "private provider detail"}})

    async def run():
        client = AsyncOpenAI(
            api_key="test-deepseek-key", base_url=DEEPSEEK_BASE_URL, max_retries=0,
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle)),
        )
        provider = DeepSeekProvider(client, DEFAULT_MODEL)
        try:
            return await triage(ChatRequest(species="dog", message="Scratching."), provider)
        finally:
            await provider.close()

    result = asyncio.run(run())
    assert result.status_code == 503
    assert result.error_type == expected
    assert result.response.next_action.startswith("Contact a veterinarian")
    assert "private provider detail" not in result.response.model_dump_json()
    assert calls == 1


@pytest.mark.parametrize("error_class, expected", [
    (httpx.ConnectError, "provider_connection"),
    (httpx.ReadTimeout, "provider_timeout"),
])
def test_real_sdk_connection_and_timeout_errors_are_classified(error_class, expected):
    def handle(request):
        raise error_class("synthetic network failure", request=request)

    async def run():
        client = AsyncOpenAI(
            api_key="test-deepseek-key", base_url=DEEPSEEK_BASE_URL, max_retries=0,
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle)),
        )
        provider = DeepSeekProvider(client, DEFAULT_MODEL)
        try:
            return await triage(ChatRequest(species="dog", message="Scratching."), provider)
        finally:
            await provider.close()

    result = asyncio.run(run())
    assert result.status_code == 503
    assert result.error_type == expected
    assert result.response.next_action.startswith("Contact a veterinarian")
