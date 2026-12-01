"""Run with: uv run uvicorn backend.main:app --reload."""

import asyncio
from contextlib import asynccontextmanager
from time import perf_counter
from typing import Annotated
from uuid import uuid4

from fastapi import Body, Depends, FastAPI, HTTPException, Request, Response

from backend.examples import CHAT_EXAMPLES, RAG_EXAMPLES, SEARCH_EXAMPLES
from backend.knowledge import KnowledgeCard, SearchRequest, SearchResult, load_cards
from backend.observability import log_result
from backend.providers import Provider, create_provider
from backend.retrieval import RetrievalFailure, Retriever, create_retriever
from backend.schemas import ChatRequest, ChatResponse, HealthResponse, Species
from backend.streaming import ChatEventResponse, chat_events
from backend.triage import TriageResult, triage


@asynccontextmanager
async def lifespan(app: FastAPI):
    provider = create_provider()
    app.state.provider = provider
    app.state.retriever = create_retriever()
    try:
        yield
    finally:
        await provider.close()


def get_provider(request: Request) -> Provider:
    return request.app.state.provider


def get_retriever(request: Request) -> Retriever:
    return request.app.state.retriever


app = FastAPI(
    title="Pet Triage Demo",
    version="0.1.0",
    description=(
        "Phase 4 portfolio prototype for synthetic English cases: bounded "
        "emergency rules, one follow-up, and inspectable source-card retrieval. "
        "Compare baseline /api/chat with /api/chat/rag; /api/chat/stream streams RAG events. "
        "The default provider is an offline stub. This is not a clinical triage tool."
    ),
    lifespan=lifespan,
)


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse()


@app.post(
    "/api/chat",
    response_model=ChatResponse,
    responses={503: {"model": ChatResponse, "description": "Assessment unavailable; veterinary-contact fallback"}},
)
async def chat(
    request: Annotated[ChatRequest, Body(openapi_examples=CHAT_EXAMPLES)],
    response: Response,
    provider: Annotated[Provider, Depends(get_provider)],
) -> ChatResponse:
    started = perf_counter()
    result = await triage(request, provider)
    return finish_response(result, response, provider, started)


@app.post(
    "/api/chat/rag", response_model=ChatResponse,
    responses={503: {"model": ChatResponse, "description": "Retrieval or provider unavailable; veterinary-contact fallback"}},
)
async def chat_rag(
    request: Annotated[ChatRequest, Body(openapi_examples=RAG_EXAMPLES)],
    response: Response,
    provider: Annotated[Provider, Depends(get_provider)],
    retriever: Annotated[Retriever, Depends(get_retriever)],
) -> ChatResponse:
    started = perf_counter()
    result = await triage(request, provider, retriever=retriever)
    return finish_response(result, response, provider, started)


@app.post(
    "/api/chat/stream", response_class=ChatEventResponse,
    responses={200: {"description": "SSE: section/status events, followed by exactly one final or error event"}},
)
async def chat_stream(
    request: Annotated[ChatRequest, Body(openapi_examples=RAG_EXAMPLES)],
    provider: Annotated[Provider, Depends(get_provider)],
    retriever: Annotated[Retriever, Depends(get_retriever)],
) -> ChatEventResponse:
    """RAG over SSE. HTTP 200 opens the stream; inspect its terminal event for success."""
    request_id = str(uuid4())
    return ChatEventResponse(
        chat_events(request, provider, retriever, request_id=request_id),
        request_id=request_id,
    )


@app.get("/api/knowledge/cards", response_model=list[KnowledgeCard], tags=["Knowledge"])
async def knowledge_cards(species: Species = "dog") -> list[KnowledgeCard]:
    return [card for card in load_cards() if card.applies_to(species)]


@app.post("/api/knowledge/search", response_model=SearchResult, tags=["Knowledge"])
async def knowledge_search(
    request: Annotated[SearchRequest, Body(openapi_examples=SEARCH_EXAMPLES)],
    retriever: Annotated[Retriever, Depends(get_retriever)],
) -> SearchResult:
    """Inspect up to three retrieved cards. Cosine scores are not medical confidence."""
    try:
        async with asyncio.timeout(5.0):
            return await asyncio.to_thread(retriever.search, request.query, request.species,
                                           request.top_k, request.region)
    except (RetrievalFailure, TimeoutError, OSError, ValueError, RuntimeError) as error:
        kind = error.kind if isinstance(error, RetrievalFailure) else "retrieval_failed"
        raise HTTPException(status_code=503, detail={
            "error": kind,
            "next_step": "Run uv run python -m backend.build_index, then restart the server.",
        }) from error


def finish_response(result: TriageResult, response: Response, provider: Provider,
                    started: float) -> ChatResponse:
    response.status_code = result.status_code
    response.headers["X-Request-ID"] = result.response.request_id
    log_result(result, provider, started)
    return result.response
