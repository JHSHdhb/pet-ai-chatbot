"""Stub-only stream delay for demonstrating progress and Stop without an API key."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from backend.providers import StubProvider, create_provider
from backend.schemas import ChatRequest


REQUEST = ChatRequest(species="dog", message="Should I bring vaccination records?", history=[])


@pytest.fixture
def sleep(monkeypatch):
    mock = AsyncMock()
    monkeypatch.setattr("backend.providers.asyncio.sleep", mock)
    return mock


def test_default_delay_is_zero(monkeypatch):
    monkeypatch.setenv("TRIAGE_PROVIDER", "stub")
    monkeypatch.delenv("STUB_STREAM_DELAY_SECONDS", raising=False)
    assert create_provider().stream_delay == 0.0


@pytest.mark.parametrize("raw, expected", [("2", 2.0), ("0.5", 0.5), ("0", 0.0), ("10", 10.0)])
def test_env_sets_delay(monkeypatch, raw, expected):
    monkeypatch.setenv("TRIAGE_PROVIDER", "stub")
    monkeypatch.setenv("STUB_STREAM_DELAY_SECONDS", raw)
    assert create_provider().stream_delay == expected


@pytest.mark.parametrize("raw", ["abc", "-1", "10.5", "nan", "inf", ""])
def test_rejects_invalid_delay(monkeypatch, raw):
    monkeypatch.setenv("TRIAGE_PROVIDER", "stub")
    monkeypatch.setenv("STUB_STREAM_DELAY_SECONDS", raw)
    with pytest.raises(ValueError, match="STUB_STREAM_DELAY_SECONDS"):
        create_provider()


def test_stream_waits_for_delay(sleep):
    draft = asyncio.run(StubProvider(stream_delay=2.0).generate_stream(REQUEST))
    sleep.assert_awaited_once_with(2.0)
    assert draft.route == "contact_vet"


def test_non_stream_generate_has_no_delay(sleep):
    asyncio.run(StubProvider(stream_delay=2.0).generate(REQUEST))
    sleep.assert_not_awaited()


def test_zero_delay_does_not_sleep(sleep):
    asyncio.run(StubProvider().generate_stream(REQUEST))
    sleep.assert_not_awaited()


def test_delay_is_cancellable():
    async def run():
        task = asyncio.create_task(StubProvider(stream_delay=5.0).generate_stream(REQUEST))
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run())


def test_subclass_that_skips_init_still_streams(sleep):
    class CustomStub(StubProvider):
        def __init__(self):
            pass

    draft = asyncio.run(CustomStub().generate_stream(REQUEST))
    sleep.assert_not_awaited()
    assert draft.route == "contact_vet"
