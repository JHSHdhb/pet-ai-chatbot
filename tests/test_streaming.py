import asyncio
import json
import logging
import time
from uuid import uuid4

import pytest

from backend.knowledge import EMBEDDING_MODEL, SearchMatch, SearchResult, load_cards
from backend.providers import ProviderFailure, StubProvider
from backend.retrieval import UnavailableRetriever
from backend.schemas import ChatRequest, RagDraft
from backend.streaming import ChatEventResponse, chat_events
from backend.triage import CONTACT_ACTION, EMERGENCY_ACTION


CARD = next(card for card in load_cards() if card.id == "prep_medication_list")
QUESTION = "Should supplements go on the medication list for a vet visit?"


class FixedRetriever:
    def __init__(self, *, empty=False, card=CARD):
        self.empty = empty
        self.card = card
        self.calls = 0

    def search(self, *args):
        self.calls += 1
        return SearchResult(
            matches=[] if self.empty else [SearchMatch(card=self.card, score=0.8)],
            model_id=EMBEDDING_MODEL, index_version="test", min_score=0.4,
        )


class RecordingProvider(StubProvider):
    def __init__(self, *, error=None, draft=None):
        self.calls = 0
        self.error = error
        self.draft = draft

    async def generate_stream(self, request, *, evidence=None):
        self.calls += 1
        if self.error:
            raise self.error
        return self.draft or await super().generate_stream(request, evidence=evidence)


class WaitingProvider(StubProvider):
    def __init__(self):
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.cancelled = False

    async def generate_stream(self, request, *, evidence=None):
        self.started.set()
        try:
            await self.release.wait()
            return await super().generate_stream(request, evidence=evidence)
        except asyncio.CancelledError:
            self.cancelled = True
            raise


def parse_events(body):
    if isinstance(body, bytes):
        body = body.decode()
    events = []
    for frame in body.split("\n\n"):
        if not frame.strip() or frame.startswith(":"):
            continue
        fields = dict(line.split(": ", 1) for line in frame.splitlines())
        fields["data"] = json.loads(fields["data"])
        events.append(fields)
    return events


def test_rag_stream_contract_matches_json_result(client, use_provider, use_retriever):
    provider = use_provider(RecordingProvider())
    use_retriever(FixedRetriever())
    payload = {"species": "dog", "message": QUESTION}
    response = client.post("/api/chat/stream", json=payload)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["x-accel-buffering"] == "no"
    assert "no-transform" in response.headers["cache-control"]
    assert "content-length" not in response.headers
    events = parse_events(response.text)
    assert [event["event"] for event in events] == ["section", "status", "status", "final"]
    assert events[0]["data"]["next_action"] == CONTACT_ACTION
    assert "reason" not in events[0]["data"]
    assert [event["data"]["stage"] for event in events[1:3]] == ["retrieving", "generating"]
    request_id = response.headers["x-request-id"]
    assert [event["id"] for event in events] == [f"{request_id}:{i}" for i in range(1, 5)]
    assert {event["data"]["request_id"] for event in events} == {request_id}
    actual = events[-1]["data"]
    expected = client.post("/api/chat/rag", json=payload).json()
    assert {k: v for k, v in actual.items() if k != "request_id"} == {k: v for k, v in expected.items() if k != "request_id"}
    assert provider.calls == 1


@pytest.mark.parametrize("message, action", [
    ("My cat cannot pee.", EMERGENCY_ACTION),
    ("My cat is straining in the litter box.", "Contact an emergency veterinarian now for guidance."),
    ("My dog seems off.", CONTACT_ACTION),
])
def test_rule_actions_arrive_without_retrieval_or_generation(client, use_provider, use_retriever, message, action):
    provider = use_provider(RecordingProvider(error=AssertionError("Must not call provider")))
    retriever = FixedRetriever()
    use_retriever(retriever)
    events = parse_events(client.post("/api/chat/stream", json={"species": "cat", "message": message}).text)
    assert [event["event"] for event in events] == ["section", "final"]
    assert events[0]["data"]["next_action"] == action
    assert events[-1]["data"]["next_action"] == action
    assert provider.calls == retriever.calls == 0


def test_empty_retrieval_finishes_without_generation(client, use_provider, use_retriever):
    provider = use_provider(RecordingProvider())
    use_retriever(FixedRetriever(empty=True))
    events = parse_events(client.post("/api/chat/stream", json={"species": "dog", "message": QUESTION}).text)
    assert events[-1]["event"] == "final"
    assert events[-1]["data"]["sources"] == []
    assert "does not support" in events[-1]["data"]["reason"]
    assert provider.calls == 0


def test_validated_emergency_upgrades_early_contact_action(client, use_provider, use_retriever):
    card = next(card for card in load_cards() if card.id == "dog_xylitol")
    use_retriever(FixedRetriever(card=card))
    use_provider(RecordingProvider(draft=RagDraft(
        route="emergency_now", reason=card.text, question=None, source_ids=[card.id], evidence_sufficient=True,
    )))
    events = parse_events(client.post("/api/chat/stream", json={"species": "dog", "message": "My dog ate gum with xylitol."}).text)
    sections = [event["data"] for event in events if event["event"] == "section"]
    assert [section["next_action"] for section in sections] == [CONTACT_ACTION, EMERGENCY_ACTION]
    assert sections[-1]["source_ids"] == [card.id]
    assert events[-1]["data"]["route"] == "emergency_now"


def test_second_turn_cannot_stream_another_question(client, use_provider, use_retriever):
    use_retriever(FixedRetriever())
    use_provider(RecordingProvider(draft=RagDraft(
        route="ask_followup", reason="More information is needed.", question="How old is the dog?",
        source_ids=[CARD.id], evidence_sufficient=True,
    )))
    events = parse_events(client.post("/api/chat/stream", json={
        "species": "dog", "message": "I am unsure.",
        "history": [{"role": "user", "content": QUESTION}],
    }).text)
    assert events[-1]["event"] == "error"
    assert events[-1]["data"]["error_type"] == "invalid_followup"
    assert events[-1]["data"]["question"] is None


def test_missing_index_emits_terminal_error_after_headers(client, use_retriever):
    use_retriever(UnavailableRetriever("index_not_built"))
    response = client.post("/api/chat/stream", json={"species": "dog", "message": QUESTION})
    assert response.status_code == 200
    events = parse_events(response.text)
    assert events[-1]["event"] == "error"
    assert events[-1]["data"]["error_type"] == "index_not_built"
    assert events[-1]["data"]["next_action"] == CONTACT_ACTION
    assert sum(event["event"] in {"error", "final"} for event in events) == 1


@pytest.mark.parametrize("error, kind", [
    (ProviderFailure("provider_connection"), "provider_connection"),
    (ProviderFailure("incomplete_response"), "incomplete_response"),
    (RuntimeError("private upstream detail"), "internal_error"),
])
def test_provider_failures_have_one_terminal_and_no_private_detail(client, use_provider, use_retriever, error, kind):
    use_provider(RecordingProvider(error=error))
    use_retriever(FixedRetriever())
    response = client.post("/api/chat/stream", json={"species": "dog", "message": QUESTION})
    events = parse_events(response.text)
    assert [event["event"] for event in events].count("error") == 1
    assert all(event["event"] != "final" for event in events)
    assert events[-1]["data"]["error_type"] == kind
    assert "private upstream detail" not in response.text


@pytest.mark.parametrize("draft, terminal", [
    (RagDraft(route="contact_vet", reason="Give 10 mg of aspirin.", question=None,
              source_ids=[CARD.id], evidence_sufficient=True), "error"),
    (RagDraft(route="contact_vet", reason="Unsupported text must not appear.", question=None,
              source_ids=["invented"], evidence_sufficient=True), "error"),
    (RagDraft(route="contact_vet", reason="Unsupported text must not appear.", question=None,
              source_ids=[], evidence_sufficient=False), "final"),
])
def test_unvalidated_model_content_never_appears_in_any_event(client, use_provider, use_retriever, draft, terminal):
    use_provider(RecordingProvider(draft=draft))
    use_retriever(FixedRetriever())
    response = client.post("/api/chat/stream", json={"species": "dog", "message": QUESTION})
    events = parse_events(response.text)
    assert events[-1]["event"] == terminal
    assert draft.reason not in response.text
    assert events[-1]["data"]["sources"] == []


def test_invalid_input_is_json_422_before_stream_opens(client):
    response = client.post("/api/chat/stream", json={"species": "dog", "message": "   "})
    assert response.status_code == 422
    assert response.headers["content-type"] == "application/json"
    schema = client.get("/openapi.json").json()
    assert "text/event-stream" in schema["paths"]["/api/chat/stream"]["post"]["responses"]["200"]["content"]


def test_provider_timeout_cancels_work_and_emits_one_error():
    async def run():
        provider = WaitingProvider()
        frames = [frame async for frame in chat_events(
            ChatRequest(species="dog", message=QUESTION), provider, FixedRetriever(),
            request_id=str(uuid4()), timeout=0.01, heartbeat=0.003,
        )]
        assert provider.cancelled
        assert any(frame.startswith(b": keep-alive") for frame in frames)
        events = parse_events(b"".join(frames))
        assert events[-1]["event"] == "error"
        assert events[-1]["data"]["error_type"] == "provider_timeout"
        assert sum(event["event"] in {"error", "final"} for event in events) == 1
    asyncio.run(run())


def test_retrieval_timeout_prevents_generation():
    class SlowRetriever(FixedRetriever):
        def search(self, *args):
            time.sleep(0.05)
            return super().search(*args)

    async def run():
        provider = RecordingProvider()
        events = parse_events(b"".join([frame async for frame in chat_events(
            ChatRequest(species="dog", message=QUESTION), provider, SlowRetriever(),
            request_id="retrieval-timeout", retrieval_timeout=0.01,
        )]))
        assert events[-1]["event"] == "error"
        assert events[-1]["data"]["error_type"] == "retrieval_failed"
        assert provider.calls == 0
    asyncio.run(run())


def test_useful_action_is_sent_while_generation_is_still_blocked():
    async def run():
        provider = WaitingProvider()
        frames = []
        section_sent = asyncio.Event()
        response = ChatEventResponse(chat_events(
            ChatRequest(species="dog", message=QUESTION), provider, FixedRetriever(),
            request_id="early-action",
        ), request_id="early-action")

        async def receive():
            await asyncio.Event().wait()

        async def send(message):
            if message["type"] == "http.response.body" and message.get("body"):
                frames.append(message["body"])
                if b"event: section\n" in message["body"]:
                    section_sent.set()

        task = asyncio.create_task(response({"type": "http", "asgi": {"spec_version": "2.4"}}, receive, send))
        async with asyncio.timeout(2):
            await provider.started.wait()
            await section_sent.wait()
            assert not task.done()
            assert not any(b"event: final" in frame for frame in frames)
            assert parse_events(b"".join(frames))[0]["data"]["next_action"] == CONTACT_ACTION
            provider.release.set()
            await task
        assert parse_events(b"".join(frames))[-1]["event"] == "final"
    asyncio.run(run())


@pytest.mark.parametrize("spec_version", ["2.0", "2.4"])
def test_client_disconnect_cancels_pending_generation(spec_version):
    async def run():
        provider = WaitingProvider()
        frames = []
        disconnect = asyncio.Event()
        response = ChatEventResponse(chat_events(
            ChatRequest(species="dog", message=QUESTION), provider, FixedRetriever(),
            request_id="cancel-test",
        ), request_id="cancel-test")

        async def receive():
            await disconnect.wait()
            return {"type": "http.disconnect"}

        async def send(message):
            frames.append(message.get("body", b""))

        async with asyncio.timeout(2):
            task = asyncio.create_task(response({"type": "http", "asgi": {"spec_version": spec_version}}, receive, send))
            await provider.started.wait()
            disconnect.set()
            await task
        assert provider.cancelled
        assert not any(b"event: final" in frame or b"event: error" in frame for frame in frames)
    asyncio.run(run())


@pytest.mark.parametrize("failure", ["blocked", "broken"])
def test_failed_client_writes_cancel_generation(failure):
    async def run():
        provider = WaitingProvider()
        response = ChatEventResponse(chat_events(
            ChatRequest(species="dog", message=QUESTION), provider, FixedRetriever(),
            request_id="write-failure",
        ), request_id="write-failure", send_timeout=0.05)

        async def receive():
            await asyncio.Event().wait()

        async def send(message):
            if message["type"] == "http.response.body":
                await provider.started.wait()
                if failure == "broken":
                    raise OSError("broken connection")
                await asyncio.Event().wait()

        async with asyncio.timeout(2):
            await response({"type": "http", "asgi": {"spec_version": "2.4"}}, receive, send)
        assert provider.cancelled
    asyncio.run(run())


def test_five_concurrent_streams_are_independent():
    async def run():
        class BarrierProvider(StubProvider):
            calls = 0
            ready = asyncio.Event()

            async def generate_stream(self, request, *, evidence=None):
                self.calls += 1
                if self.calls == 5:
                    self.ready.set()
                await self.ready.wait()
                return await super().generate_stream(request, evidence=evidence)

        provider = BarrierProvider()

        async def collect(index):
            frames = [frame async for frame in chat_events(
                ChatRequest(species="dog", message=QUESTION), provider, FixedRetriever(), request_id=f"parallel-{index}",
            )]
            return parse_events(b"".join(frames))

        async with asyncio.timeout(2):
            results = await asyncio.gather(*(collect(index) for index in range(5)))
        assert provider.calls == 5
        for index, events in enumerate(results):
            assert {event["data"]["request_id"] for event in events} == {f"parallel-{index}"}
            assert sum(event["event"] in {"error", "final"} for event in events) == 1
            assert events[-1]["data"]["source_ids"] == [CARD.id]
    asyncio.run(run())


def test_stream_logs_do_not_contain_request_text(client, use_retriever, caplog):
    use_retriever(FixedRetriever())
    with caplog.at_level(logging.INFO, logger="uvicorn.error.pet_triage"):
        response = client.post("/api/chat/stream", json={"species": "dog", "message": QUESTION})
    record = next(json.loads(record.message) for record in caplog.records if record.name == "uvicorn.error.pet_triage")
    assert record["request_id"] == response.headers["x-request-id"]
    assert record["transport"] == "sse"
    assert record["first_action_ms"] >= 0
    assert QUESTION not in caplog.text
