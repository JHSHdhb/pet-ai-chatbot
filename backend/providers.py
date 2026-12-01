"""Async provider boundary, with a deterministic offline implementation."""

import asyncio
import math
import os
from typing import Any, Protocol

from pydantic import ValidationError

from backend.knowledge import KnowledgeCard
from backend.prompts import JSON_PROMPT, rag_prompt
from backend.schemas import ChatRequest, ModelDraft, RagDraft
from backend.sources import SOURCE_NOTES


DEFAULT_MODEL = "deepseek-flash"
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
ORDINARY_FIXTURE = "I'm taking my dog to the vet. Should I include supplements on my medication list?"


class ProviderFailure(Exception):
    """A bounded, non-sensitive failure category suitable for request logs."""

    def __init__(self, kind: str):
        self.kind = kind
        super().__init__(kind)


class Provider(Protocol):
    name: str
    model: str

    async def generate(self, request: ChatRequest, *, evidence: list[KnowledgeCard] | None = None) -> ModelDraft: ...

    async def generate_stream(self, request: ChatRequest, *, evidence: list[KnowledgeCard] | None = None) -> ModelDraft: ...

    async def close(self) -> None: ...


class StubProvider:
    name = "stub"
    model = "fixed-v2"
    stream_delay = 0.0  # class default keeps subclasses that skip __init__ working

    def __init__(self, stream_delay: float = 0.0) -> None:
        # Demo-only pause before a streamed draft, so progress and Stop are visible offline.
        self.stream_delay = stream_delay

    async def generate(self, request: ChatRequest, *, evidence: list[KnowledgeCard] | None = None) -> ModelDraft:
        if evidence is not None:
            # An inspectable echo for offline plumbing tests, not a quality judge.
            return RagDraft(
                route="contact_vet",
                reason=evidence[0].text if evidence else "The available evidence does not answer this question.",
                question=None, source_ids=[evidence[0].id] if evidence else [],
                evidence_sufficient=bool(evidence),
            )
        text = request.message.lower().replace("’", "'")
        if text == ORDINARY_FIXTURE.lower():
            return ModelDraft(
                route="contact_vet",
                reason=SOURCE_NOTES["fda_medication_errors"],
                question=None,
                source_ids=["fda_medication_errors"],
            )
        return ModelDraft(
            route="contact_vet",
            reason="This demo cannot determine the urgency of these symptoms.",
            question=None,
            source_ids=[],
        )

    async def generate_stream(self, request: ChatRequest, *, evidence: list[KnowledgeCard] | None = None) -> ModelDraft:
        if self.stream_delay > 0:
            await asyncio.sleep(self.stream_delay)
        return await self.generate(request, evidence=evidence)

    async def close(self) -> None:
        pass


class UnavailableProvider:
    name = "deepseek"
    model = "unavailable"

    def __init__(self, kind: str):
        self.kind = kind

    async def generate(self, request: ChatRequest, *, evidence: list[KnowledgeCard] | None = None) -> ModelDraft:
        raise ProviderFailure(self.kind)

    async def generate_stream(self, request: ChatRequest, *, evidence: list[KnowledgeCard] | None = None) -> ModelDraft:
        raise ProviderFailure(self.kind)

    async def close(self) -> None:
        pass


class DeepSeekProvider:
    name = "deepseek"

    def __init__(self, client: Any, model: str):
        self.client = client
        self.model = model

    def _arguments(self, request: ChatRequest, evidence: list[KnowledgeCard] | None, *, stream: bool) -> dict:
        return {
            "model": self.model,
            "messages": [
                {"role": "system", "content": JSON_PROMPT if evidence is None else rag_prompt(evidence)},
                {"role": "user", "content": request.model_dump_json()},
            ],
            "response_format": {"type": "json_object"},
            "max_tokens": 1_200,
            "stream": stream,
            "extra_body": {"thinking": {"type": "disabled"}},
        }

    async def generate(self, request: ChatRequest, *, evidence: list[KnowledgeCard] | None = None) -> ModelDraft:
        try:
            result = await self.client.chat.completions.create(**self._arguments(request, evidence, stream=False))
        except Exception as error:
            raise _provider_failure(error) from error

        if not result.choices:
            raise ProviderFailure("invalid_model_output")
        choice = result.choices[0]
        message = choice.message
        if choice.finish_reason == "content_filter" or getattr(message, "refusal", None):
            raise ProviderFailure("model_refusal")
        if choice.finish_reason != "stop":
            raise ProviderFailure("incomplete_response")
        if not isinstance(message.content, str) or not message.content.strip():
            raise ProviderFailure("invalid_model_output")
        return _parse_draft(message.content, evidence)

    async def generate_stream(self, request: ChatRequest, *, evidence: list[KnowledgeCard] | None = None) -> ModelDraft:
        """Consume real upstream deltas, but never expose unvalidated partial JSON."""
        upstream = None
        try:
            upstream = await self.client.chat.completions.create(**self._arguments(request, evidence, stream=True))
            parts = []
            length = 0
            finished = False
            async for chunk in upstream:
                # Some compatible providers send a final usage-only chunk.
                if not chunk.choices:
                    continue
                if finished or len(chunk.choices) != 1 or chunk.choices[0].index != 0:
                    raise ProviderFailure("invalid_model_output")
                choice = chunk.choices[0]
                delta = choice.delta
                if getattr(delta, "refusal", None) or choice.finish_reason == "content_filter":
                    raise ProviderFailure("model_refusal")
                if getattr(delta, "tool_calls", None) or getattr(delta, "function_call", None):
                    raise ProviderFailure("invalid_model_output")
                if delta.content is not None:
                    if not isinstance(delta.content, str):
                        raise ProviderFailure("invalid_model_output")
                    length += len(delta.content)
                    if length > 16_000:
                        raise ProviderFailure("invalid_model_output")
                    parts.append(delta.content)
                if choice.finish_reason is not None:
                    if choice.finish_reason != "stop":
                        raise ProviderFailure("incomplete_response")
                    finished = True
            if not finished:
                raise ProviderFailure("incomplete_response")
            return _parse_draft("".join(parts), evidence)
        except ProviderFailure:
            raise
        except Exception as error:
            raise _provider_failure(error) from error
        finally:
            if upstream is not None:
                # This per-request stream owns its response, not the shared client.
                await upstream.close()

    async def close(self) -> None:
        await self.client.close()


def _parse_draft(content: str, evidence: list[KnowledgeCard] | None) -> ModelDraft:
    try:
        schema = ModelDraft if evidence is None else RagDraft
        return schema.model_validate_json(content, strict=True)
    except ValidationError as error:
        raise ProviderFailure("invalid_model_output") from error


def _provider_failure(error: Exception) -> ProviderFailure:
    if isinstance(error, TimeoutError) or type(error).__name__ in {"APITimeoutError", "ReadTimeout"}:
        kind = "provider_timeout"
    elif type(error).__name__ in {"APIConnectionError", "ReadError", "RemoteProtocolError"}:
        kind = "provider_connection"
    else:
        kind = {
            401: "provider_authentication", 402: "provider_balance", 429: "provider_rate_limit",
            400: "provider_request_error", 404: "provider_request_error", 422: "provider_request_error",
        }.get(getattr(error, "status_code", None), "provider_error")
    return ProviderFailure(kind)


MAX_STUB_STREAM_DELAY = 10.0


def _stub_stream_delay() -> float:
    raw = os.environ.get("STUB_STREAM_DELAY_SECONDS")
    if raw is None:
        return 0.0
    try:
        delay = float(raw)
    except ValueError:
        delay = math.nan
    if not (math.isfinite(delay) and 0 <= delay <= MAX_STUB_STREAM_DELAY):
        raise ValueError("STUB_STREAM_DELAY_SECONDS must be a number from 0 to 10")
    return delay


def create_provider() -> Provider:
    mode = os.environ.get("TRIAGE_PROVIDER", "stub").strip().lower()
    if mode == "stub":
        return StubProvider(stream_delay=_stub_stream_delay())
    if mode not in {"deepseek", "deepseek-ai"}:
        return UnavailableProvider("invalid_provider_configuration")
    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        return UnavailableProvider("missing_api_key")
    # Lazy import keeps emergency rules available even if SDK setup is incomplete.
    try:
        from openai import AsyncOpenAI
    except ImportError:
        return UnavailableProvider("missing_model_sdk")

    client = AsyncOpenAI(
        api_key=api_key,
        base_url=DEEPSEEK_BASE_URL,
        timeout=20.0,
        max_retries=0,
    )
    return DeepSeekProvider(client, os.environ.get("DEEPSEEK_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL)
