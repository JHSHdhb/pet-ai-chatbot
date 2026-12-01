"""Emergency-first triage with one follow-up and a bounded async provider call."""

import asyncio
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from uuid import uuid4

from backend.providers import Provider, ProviderFailure
from backend.prompts import PROMPT_VERSION, RAG_PROMPT_VERSION
from backend.retrieval import RetrievalFailure, Retriever
from backend.rules import QUESTIONS, REASONS, assess, normalize
from backend.schemas import ChatRequest, ChatResponse, ModelDraft, RagDraft, Route, Source, StreamAction, StreamStatus
from backend.sources import SOURCE_REGISTRY


EMERGENCY_ACTION = "Go to the nearest emergency veterinary hospital now."
CONTACT_ACTION = "Contact a veterinarian for guidance on the next step."
URGENT_CONTACT_ACTION = "Contact an emergency veterinarian now for guidance."
GENERAL_QUESTION = "What symptoms are you seeing right now?"


@dataclass
class TriageResult:
    response: ChatResponse
    status_code: int = 200
    error_type: str | None = None
    prompt_version: str = PROMPT_VERSION
    retrieved_ids: list[str] = field(default_factory=list)
    index_version: str | None = None
    provider_called: bool = False


def _response(
    request_id: str,
    route: Route,
    reason: str,
    *,
    question: str | None = None,
    source_ids: list[str] | None = None,
    next_action: str | None = None,
    source_registry: dict[str, Source] | None = None,
) -> ChatResponse:
    ids = source_ids or []
    registry = SOURCE_REGISTRY if source_registry is None else source_registry
    return ChatResponse(
        route=route,
        next_action=next_action or (EMERGENCY_ACTION if route == "emergency_now" else CONTACT_ACTION),
        reason=reason,
        question=question,
        source_ids=ids,
        sources=[registry[source_id] for source_id in ids],
        request_id=request_id,
    )


def validate_draft(draft: ModelDraft, request: ChatRequest, *,
                   source_registry: dict[str, Source] | None = None,
                   emergency_ids: set[str] | None = None) -> None:
    registry = SOURCE_REGISTRY if source_registry is None else source_registry
    allowed_emergencies = {"cornell_urgent_care"} if emergency_ids is None else emergency_ids
    if len(set(draft.source_ids)) != len(draft.source_ids) or any(source_id not in registry for source_id in draft.source_ids):
        raise ProviderFailure("invalid_citations")
    if draft.route == "ask_followup":
        if request.is_followup or not draft.question or draft.question.count("?") != 1 or len(draft.question) > 240:
            raise ProviderFailure("invalid_followup")
    elif draft.question is not None:
        raise ProviderFailure("invalid_followup")
    if not draft.reason.strip() or "?" in draft.reason:
        raise ProviderFailure("invalid_model_output")
    if draft.route == "emergency_now" and not allowed_emergencies.intersection(draft.source_ids):
        raise ProviderFailure("unsupported_emergency")

    text = normalize(draft.reason + " " + (draft.question or ""))
    # Narrow regression guards, not a clinical safety guarantee.
    forbidden = (
        r"\b(?:safe to wait|not an emergency|no need to|no need for|stay home|wait until|wait and see)\b",
        r"\b(?:diagnos\w*|prescrib\w*|dosage|dose)\b",
        r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|ml|milligrams?|tablets?)\b",
        r"\b(?:give|administer|try|use)\b.{0,60}\b(?:medicine|medication|ibuprofen|aspirin|paracetamol|acetaminophen)\b",
        r"https?://",
    )
    if any(re.search(pattern, text) for pattern in forbidden):
        raise ProviderFailure("conflicting_model_output")


async def triage(request: ChatRequest, provider: Provider, *, timeout: float = 20.0,
                 retriever: Retriever | None = None, retrieval_timeout: float = 5.0,
                 request_id: str | None = None, stream_provider: bool = False,
                 on_progress: Callable[[StreamAction | StreamStatus], Awaitable[None]] | None = None) -> TriageResult:
    request_id = request_id or str(uuid4())
    assessment = assess(request)
    if assessment.clear:
        reason = " ".join(REASONS[concern] for concern in QUESTIONS if concern in assessment.clear)
        return TriageResult(_response(request_id, "emergency_now", reason, source_ids=["cornell_urgent_care"]))

    if assessment.possible:
        concern = next(concern for concern in QUESTIONS if concern in assessment.possible)
        can_ask = not request.is_followup and request.species != "other"
        return TriageResult(_response(
            request_id,
            "ask_followup" if can_ask else "contact_vet",
            "The description could involve an emergency, but the current signs are unclear.",
            question=QUESTIONS[concern] if can_ask else None,
            source_ids=["cornell_urgent_care"],
            next_action=URGENT_CONTACT_ACTION,
        ))

    if request.species == "other":
        return TriageResult(_response(request_id, "contact_vet", "This demo supports cats and dogs only."))

    if assessment.past:
        return TriageResult(_response(
            request_id, "contact_vet",
            "You described a concerning past symptom. Discuss the episode and current condition with a veterinarian.",
        ))

    vague = re.search(r"\b(?:seems (?:off|unwell)|not (?:acting normally|feeling well)|is sick|something is wrong)\b", normalize(request.message))
    if vague and not request.is_followup:
        return TriageResult(_response(
            request_id, "ask_followup", "The description does not yet identify the current symptoms.",
            question=GENERAL_QUESTION,
        ))

    if on_progress is not None:
        # A server-established contact action can be shown before any model text.
        # No urgency label or retrieved claim is inferred from similarity alone.
        await on_progress(StreamAction(request_id=request_id, next_action=CONTACT_ACTION))

    evidence = None
    registry = None
    emergency_ids = None
    metadata = {"prompt_version": PROMPT_VERSION}
    if retriever is not None:
        metadata = {"prompt_version": RAG_PROMPT_VERSION}
        if on_progress is not None:
            await on_progress(StreamStatus(request_id=request_id, stage="retrieving"))
        query = "\n".join(
            [request.message] + [item.content for item in request.history if item.role == "user"]
        )
        try:
            async with asyncio.timeout(retrieval_timeout):
                retrieved = await asyncio.to_thread(retriever.search, query, request.species)
        except (RetrievalFailure, TimeoutError, OSError, ValueError, RuntimeError) as error:
            kind = error.kind if isinstance(error, RetrievalFailure) else "retrieval_failed"
            return TriageResult(
                _response(request_id, "contact_vet", "An assessment is unavailable. A veterinarian can advise on the next step."),
                status_code=503, error_type=kind, **metadata,
            )
        evidence = [match.card for match in retrieved.matches]
        metadata.update(retrieved_ids=[card.id for card in evidence], index_version=retrieved.index_version)
        if not evidence:
            return _insufficient_evidence(request_id, metadata)
        registry = {card.id: card.source() for card in evidence}
        emergency_ids = {card.id for card in evidence if card.emergency_evidence}

    try:
        if on_progress is not None:
            await on_progress(StreamStatus(request_id=request_id, stage="generating"))
        generate = provider.generate_stream if stream_provider else provider.generate
        async with asyncio.timeout(timeout):
            draft = await generate(request) if evidence is None else await generate(request, evidence=evidence)
        if evidence is not None:
            if not isinstance(draft, RagDraft):
                raise ProviderFailure("invalid_model_output")
            if not draft.evidence_sufficient:
                return _insufficient_evidence(request_id, {**metadata, "provider_called": True})
            if not draft.source_ids:
                raise ProviderFailure("missing_citations")
        validate_draft(draft, request, source_registry=registry, emergency_ids=emergency_ids)
        return TriageResult(_response(
            request_id, draft.route, draft.reason,
            question=draft.question, source_ids=draft.source_ids, source_registry=registry,
        ), provider_called=True, **metadata)
    except (ProviderFailure, TimeoutError, ValueError) as error:
        kind = error.kind if isinstance(error, ProviderFailure) else "provider_timeout" if isinstance(error, TimeoutError) else "invalid_model_output"
        return TriageResult(
            _response(request_id, "contact_vet", "An assessment is unavailable. A veterinarian can advise on the next step."),
            status_code=503,
            error_type=kind,
            provider_called=True,
            **metadata,
        )


def _insufficient_evidence(request_id: str, metadata: dict) -> TriageResult:
    return TriageResult(
        _response(request_id, "contact_vet", "The available reference material does not support an answer to this question."),
        error_type="insufficient_evidence", **metadata,
    )
