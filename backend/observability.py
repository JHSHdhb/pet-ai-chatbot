"""Request metadata only; no symptom text, provider content, or credentials."""

import json
import logging
from time import perf_counter

from backend.providers import Provider
from backend.triage import TriageResult


logger = logging.getLogger("uvicorn.error.pet_triage")


def log_result(result: TriageResult, provider: Provider, started: float, **extra) -> None:
    logger.info(json.dumps({
        "request_id": result.response.request_id,
        "route": result.response.route,
        "duration_ms": round((perf_counter() - started) * 1_000, 2),
        "provider": provider.name,
        "model": provider.model,
        "prompt_version": result.prompt_version,
        "error_type": result.error_type,
        "provider_called": result.provider_called,
        "retrieved_ids": result.retrieved_ids,
        "index_version": result.index_version,
        **extra,
    }))
