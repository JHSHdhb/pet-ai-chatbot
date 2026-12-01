import asyncio
import json

import httpx
from openai import AsyncOpenAI
import pytest

from backend.knowledge import load_cards
from backend.providers import DEFAULT_MODEL, DEEPSEEK_BASE_URL, DeepSeekProvider, ProviderFailure
from backend.schemas import ChatRequest, RagDraft


CARD = next(card for card in load_cards() if card.id == "prep_medication_list")
DRAFT = {"route": "contact_vet", "reason": CARD.text, "question": None,
         "source_ids": [CARD.id], "evidence_sufficient": True}
REQUEST = ChatRequest(species="dog", message="Should supplements go on the medication list?")


def chunk(content=None, *, finish=None, **delta):
    return ("data: " + json.dumps({
        "id": "test-chunk", "object": "chat.completion.chunk", "created": 0, "model": DEFAULT_MODEL,
        "choices": [{"index": 0, "delta": {"content": content, **delta}, "finish_reason": finish}],
    }) + "\n\n").encode()


class WireStream(httpx.AsyncByteStream):
    def __init__(self, blocks, *, error=None, wait=False):
        self.blocks = blocks
        self.error = error
        self.wait = wait
        self.started = asyncio.Event()
        self.closed = False

    async def __aiter__(self):
        for block in self.blocks:
            yield block
        self.started.set()
        if self.wait:
            await asyncio.Event().wait()
        if self.error:
            raise self.error

    async def aclose(self):
        # Cancellation must still permit asynchronous resource cleanup.
        await asyncio.sleep(0)
        self.closed = True


def make_provider(wire, seen):
    def handle(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200, headers={"Content-Type": "text/event-stream"}, stream=wire)

    sdk = AsyncOpenAI(api_key="test-key", base_url=DEEPSEEK_BASE_URL, max_retries=0,
                      http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle)))
    return DeepSeekProvider(sdk, DEFAULT_MODEL)


def test_real_sdk_stream_handles_split_frames_and_validates_rag_json():
    async def run():
        text = json.dumps(DRAFT)
        data = chunk(None, role="assistant") + chunk(text[:31]) + chunk(text[31:]) + chunk(finish="stop") + b"data: [DONE]\n\n"
        wire = WireStream([data[i:i + 13] for i in range(0, len(data), 13)])
        seen = []
        provider = make_provider(wire, seen)
        try:
            draft = await provider.generate_stream(REQUEST, evidence=[CARD])
            assert draft == RagDraft.model_validate(DRAFT)
            assert wire.closed
            assert not provider.client.is_closed()
            assert len(seen) == 1
            assert seen[0]["stream"] is True
            assert seen[0]["thinking"] == {"type": "disabled"}
            assert seen[0]["max_tokens"] == 1_200
            assert seen[0]["response_format"] == {"type": "json_object"}
            assert CARD.id in seen[0]["messages"][0]["content"]
        finally:
            await provider.close()
    asyncio.run(run())


@pytest.mark.parametrize("blocks, expected", [
    ([chunk(json.dumps(DRAFT))], "incomplete_response"),
    ([chunk(json.dumps(DRAFT), finish="length")], "incomplete_response"),
    ([chunk(json.dumps(DRAFT), finish="content_filter")], "model_refusal"),
    ([chunk(None, refusal="no")], "model_refusal"),
    ([chunk(None, tool_calls=[{"index": 0, "id": "call", "type": "function", "function": {"name": "bad", "arguments": "{}"}}])], "invalid_model_output"),
    ([chunk('{"route":', finish="stop")], "invalid_model_output"),
    ([chunk(" " * 16_001)], "invalid_model_output"),
    ([chunk(json.dumps(DRAFT), finish="stop"), chunk("unexpected")], "invalid_model_output"),
])
def test_rejected_upstream_streams_close_without_returning_partial_data(blocks, expected):
    async def run():
        wire = WireStream(blocks)
        seen = []
        provider = make_provider(wire, seen)
        try:
            with pytest.raises(ProviderFailure) as error:
                await provider.generate_stream(REQUEST, evidence=[CARD])
            assert error.value.kind == expected
            assert wire.closed
            assert len(seen) == 1
        finally:
            await provider.close()
    asyncio.run(run())


@pytest.mark.parametrize("error, expected", [
    (httpx.ReadError("private detail"), "provider_connection"),
    (httpx.ReadTimeout("private detail"), "provider_timeout"),
])
def test_network_failure_mid_stream_is_bounded_and_closed(error, expected):
    async def run():
        wire = WireStream([chunk('{"route":')], error=error)
        provider = make_provider(wire, [])
        try:
            with pytest.raises(ProviderFailure) as caught:
                await provider.generate_stream(REQUEST, evidence=[CARD])
            assert str(caught.value) == expected
            assert wire.closed
        finally:
            await provider.close()
    asyncio.run(run())


@pytest.mark.parametrize("method", ["cancel", "timeout"])
def test_cancellation_closes_only_the_request_stream(method):
    async def run():
        wire = WireStream([chunk('{"route":')], wait=True)
        provider = make_provider(wire, [])
        try:
            if method == "cancel":
                task = asyncio.create_task(provider.generate_stream(REQUEST, evidence=[CARD]))
                await wire.started.wait()
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            else:
                with pytest.raises(TimeoutError):
                    async with asyncio.timeout(0.01):
                        await provider.generate_stream(REQUEST, evidence=[CARD])
            assert wire.closed
            assert not provider.client.is_closed()
        finally:
            await provider.close()
    asyncio.run(run())
