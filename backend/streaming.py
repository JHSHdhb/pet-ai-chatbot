"""Validated SSE events with bounded buffering and per-connection cancellation."""

import asyncio
import json
from collections.abc import AsyncIterator
from time import perf_counter

from pydantic import BaseModel
from starlette.requests import ClientDisconnect
from starlette.responses import StreamingResponse

from backend.observability import log_result, logger
from backend.prompts import RAG_PROMPT_VERSION
from backend.providers import Provider
from backend.retrieval import Retriever
from backend.schemas import ChatRequest, ChatResponse, StreamAction, StreamError, StreamStatus
from backend.triage import CONTACT_ACTION, TriageResult, triage


class ChatEventResponse(StreamingResponse):
    """Watch disconnects even while the model is silent, on every ASGI version."""

    media_type = "text/event-stream"

    def __init__(self, content, *, request_id: str, status_code: int = 200, send_timeout: float = 10.0):
        super().__init__(content, status_code=status_code, headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "X-Request-ID": request_id,
        })
        self.send_timeout = send_timeout

    async def __call__(self, scope, receive, send) -> None:
        async def bounded_send(message):
            async with asyncio.timeout(self.send_timeout):
                await send(message)

        sender = asyncio.create_task(self.stream_response(bounded_send))
        listener = asyncio.create_task(self.listen_for_disconnect(receive))
        try:
            done, _ = await asyncio.wait((sender, listener), return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                try:
                    task.result()
                except (OSError, ClientDisconnect, TimeoutError):
                    # The client is gone or cannot receive; no terminal frame can
                    # be guaranteed on this connection. Cancel its work below.
                    pass
        finally:
            sender.cancel()
            listener.cancel()
            await asyncio.gather(sender, listener, return_exceptions=True)
            await self.body_iterator.aclose()


def _frame(event: str, payload: BaseModel, request_id: str, sequence: int) -> bytes:
    # JSON escapes embedded newlines, keeping each event in a single data field.
    return f"id: {request_id}:{sequence}\nevent: {event}\ndata: {payload.model_dump_json()}\n\n".encode()


async def chat_events(request: ChatRequest, provider: Provider, retriever: Retriever, *,
                      request_id: str, timeout: float = 20.0, retrieval_timeout: float = 5.0,
                      heartbeat: float = 5.0) -> AsyncIterator[bytes]:
    started = perf_counter()
    queue: asyncio.Queue[StreamAction | StreamStatus | TriageResult] = asyncio.Queue(maxsize=4)
    phase = None

    async def progress(update: StreamAction | StreamStatus) -> None:
        nonlocal phase
        if isinstance(update, StreamStatus):
            phase = update.stage
        await queue.put(update)

    async def produce() -> None:
        try:
            result = await triage(
                request, provider, retriever=retriever, request_id=request_id,
                timeout=timeout, retrieval_timeout=retrieval_timeout,
                stream_provider=True, on_progress=progress,
            )
        except Exception:
            # Unexpected errors must not leak implementation or upstream details.
            # CancelledError is deliberately not caught.
            result = TriageResult(ChatResponse(
                request_id=request_id, route="contact_vet", next_action=CONTACT_ACTION,
                reason="An assessment is unavailable. A veterinarian can advise on the next step.",
            ), status_code=503, error_type="internal_error", prompt_version=RAG_PROMPT_VERSION,
                provider_called=phase == "generating")
        await queue.put(result)

    worker = asyncio.create_task(produce())
    sequence = 0
    last_action = None
    first_action_ms = None
    completed = False
    try:
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=heartbeat)
            except TimeoutError:
                yield b": keep-alive\n\n"
                continue
            if isinstance(item, TriageResult):
                if item.response.next_action != last_action:
                    sequence += 1
                    action = StreamAction(
                        request_id=request_id, next_action=item.response.next_action,
                        source_ids=item.response.source_ids, sources=item.response.sources,
                    )
                    if first_action_ms is None:
                        first_action_ms = round((perf_counter() - started) * 1_000, 2)
                    yield _frame("section", action, request_id, sequence)
                sequence += 1
                if item.status_code >= 400:
                    payload = StreamError(**item.response.model_dump(), error_type=item.error_type or "assessment_unavailable")
                    yield _frame("error", payload, request_id, sequence)
                else:
                    yield _frame("final", item.response, request_id, sequence)
                completed = True
                log_result(item, provider, started, transport="sse", first_action_ms=first_action_ms)
                return
            sequence += 1
            if isinstance(item, StreamAction):
                last_action = item.next_action
                first_action_ms = round((perf_counter() - started) * 1_000, 2)
                yield _frame("section", item, request_id, sequence)
            else:
                yield _frame("status", item, request_id, sequence)
    finally:
        if not worker.done():
            worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)
        if not completed:
            logger.info(json.dumps({
                "request_id": request_id, "transport": "sse", "error_type": "stream_disconnected",
                "provider": provider.name, "model": provider.model, "stage": phase,
                "duration_ms": round((perf_counter() - started) * 1_000, 2),
                "first_action_ms": first_action_ms,
            }))
