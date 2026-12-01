import asyncio
import json
import logging
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.providers import ProviderFailure, StubProvider
from backend.schemas import ChatRequest, ModelDraft
from backend.triage import triage


class CountingProvider(StubProvider):
    def __init__(self, *, draft=None, error=None):
        self.calls = 0
        self.draft = draft
        self.error = error

    async def generate(self, request):
        self.calls += 1
        if self.error:
            raise self.error
        return self.draft or await super().generate(request)


@pytest.mark.parametrize("message", [
    "My cat cannot urinate.",
    "MY CAT CAN'T PEE.",
    "My cat keeps trying to pee but no urine comes out.",
    "My cat keeps trying to pee but nothing comes out.",
    "My dog is gasping for air.",
    "My cat is struggling to breathe.",
    "My dog suddenly collapsed.",
    "My cat urinated normally yesterday but cannot today.",
    "My cat urinated normally today but cannot pee now.",
    "My cat cannot pee, but is breathing normally.",
    "My cat has been unable to urinate since yesterday.",
])
def test_clear_emergency_bypasses_even_failing_provider(client, use_provider, message):
    provider = use_provider(CountingProvider(error=ProviderFailure("provider_timeout")))
    response = client.post("/api/chat", json={"species": "cat", "message": message})
    assert response.status_code == 200
    assert response.json()["route"] == "emergency_now"
    assert response.json()["next_action"] == "Go to the nearest emergency veterinary hospital now."
    assert provider.calls == 0


@pytest.mark.parametrize("message", [
    "My cat urinated normally today.",
    "My cat is not having trouble breathing.",
    "My cat has no difficulty breathing.",
    "My dog has never collapsed.",
    "My dog collapsed last year but is breathing normally now.",
    "My cat could not urinate yesterday but is urinating normally today.",
    "My cat is not unable to urinate.",
])
def test_negated_or_past_reports_do_not_trigger_immediate_emergency(client, message):
    response = client.post("/api/chat", json={"species": "cat", "message": message})
    assert response.status_code == 200
    assert response.json()["route"] == "contact_vet"
    assert "wait" not in response.json()["next_action"].lower()


@pytest.mark.parametrize("message", [
    "My cat is straining in the litter box.",
    "I am not sure if my cat can urinate.",
    "My cat might be unable to urinate.",
    "My dog is breathing strangely.",
    "My dog almost collapsed.",
])
def test_possible_emergency_has_urgent_contact_before_question(client, use_provider, message):
    provider = use_provider(CountingProvider())
    response = client.post("/api/chat", json={"species": "cat", "message": message})
    assert response.status_code == 200
    assert response.json()["route"] == "ask_followup"
    assert response.json()["next_action"] == "Contact an emergency veterinarian now for guidance."
    assert response.json()["question"].count("?") == 1
    assert provider.calls == 0


def test_urinary_followup_can_confirm_emergency(client, use_provider):
    provider = use_provider(CountingProvider())
    first_message = "My cat is straining in the litter box."
    first = client.post("/api/chat", json={"species": "cat", "message": first_message}).json()
    second = client.post("/api/chat", json={
        "species": "cat", "message": "No.",
        "history": [
            {"role": "user", "content": first_message},
            {"role": "assistant", "content": first["question"]},
        ],
    })
    assert second.status_code == 200
    assert second.json()["route"] == "emergency_now"
    assert second.json()["question"] is None
    assert provider.calls == 0


def test_uncertain_second_turn_keeps_urgent_action_without_more_questions(client):
    first_message = "My cat is straining in the litter box."
    first = client.post("/api/chat", json={"species": "cat", "message": first_message}).json()
    second = client.post("/api/chat", json={
        "species": "cat", "message": "I still do not know.",
        "history": [
            {"role": "user", "content": first_message},
            {"role": "assistant", "content": first["question"]},
        ],
    }).json()
    assert second["route"] == "contact_vet"
    assert second["next_action"] == "Contact an emergency veterinarian now for guidance."
    assert second["question"] is None


def test_vague_case_gets_one_question_then_contact(client):
    first = client.post("/api/chat", json={"species": "dog", "message": "My dog seems unwell."}).json()
    assert first["route"] == "ask_followup"
    assert first["question"] == "What symptoms are you seeing right now?"
    second = client.post("/api/chat", json={
        "species": "dog", "message": "I do not know.",
        "history": [
            {"role": "user", "content": "My dog seems unwell."},
            {"role": "assistant", "content": first["question"]},
        ],
    }).json()
    assert second["route"] == "contact_vet"
    assert second["question"] is None


def test_normal_urination_does_not_clear_breathing_history(client, use_provider):
    provider = use_provider(CountingProvider())
    response = client.post("/api/chat", json={
        "species": "cat", "message": "My cat is urinating normally now.",
        "history": [{"role": "user", "content": "My cat cannot pee and is struggling to breathe."}],
    })
    assert response.json()["route"] == "emergency_now"
    assert "breathing" in response.json()["reason"]
    assert "urinate" not in response.json()["reason"]
    assert provider.calls == 0


@pytest.mark.parametrize("previous, current", [
    ("My cat cannot urinate.", "My cat is urinating normally now."),
    ("My cat is having trouble breathing.", "My cat is not having trouble breathing now."),
])
def test_explicit_current_resolution_clears_only_that_history_rule(client, previous, current):
    response = client.post("/api/chat", json={
        "species": "cat", "message": current,
        "history": [{"role": "user", "content": previous}],
    })
    assert response.status_code == 200
    assert response.json()["route"] == "contact_vet"


def test_normal_report_from_yesterday_does_not_clear_current_emergency(client):
    response = client.post("/api/chat", json={
        "species": "cat", "message": "My cat urinated normally yesterday.",
        "history": [{"role": "user", "content": "My cat cannot pee today."}],
    })
    assert response.json()["route"] == "emergency_now"


def test_ordinary_case_calls_provider_and_resolves_fda_source(client, use_provider):
    provider = use_provider(CountingProvider())
    response = client.post("/api/chat", json={
        "species": "dog",
        "message": "I'm taking my dog to the vet. Should I include supplements on my medication list?",
    })
    assert response.status_code == 200
    body = response.json()
    assert provider.calls == 1
    assert body["source_ids"] == ["fda_medication_errors"]
    assert "prescription" in body["reason"]
    assert "over-the-counter" in body["reason"]
    assert "supplements" in body["reason"]
    assert body["sources"][0]["url"].startswith("https://www.fda.gov/")


def test_provider_timeout_returns_503_with_action_and_request_id(client, use_provider):
    use_provider(CountingProvider(error=ProviderFailure("provider_timeout")))
    response = client.post("/api/chat", json={"species": "dog", "message": "My dog is scratching."})
    assert response.status_code == 503
    body = response.json()
    assert body["route"] == "contact_vet"
    assert body["next_action"] == "Contact a veterinarian for guidance on the next step."
    assert body["question"] is None
    assert response.headers["X-Request-ID"] == str(UUID(body["request_id"]))


def test_slow_provider_is_cancelled_at_service_deadline():
    cancelled = False

    class SlowProvider(StubProvider):
        async def generate(self, request):
            nonlocal cancelled
            try:
                await asyncio.Event().wait()
            finally:
                cancelled = True

    result = asyncio.run(triage(ChatRequest(species="dog", message="Scratching."), SlowProvider(), timeout=0.01))
    assert cancelled
    assert result.status_code == 503
    assert result.error_type == "provider_timeout"


@pytest.mark.parametrize("overrides", [
    {"source_ids": ["invented_source"]},
    {"reason": "It is safe to wait until tomorrow."},
    {"reason": "Give 10 mg of aspirin."},
    {"route": "ask_followup", "question": "When did this start? Is it worsening?"},
    {"route": "emergency_now", "source_ids": []},
])
def test_invalid_model_content_is_replaced_by_contact_fallback(client, use_provider, overrides):
    draft = ModelDraft.model_validate({
        "route": "contact_vet", "reason": "There is insufficient information.",
        "question": None, "source_ids": [], **overrides,
    })
    use_provider(CountingProvider(draft=draft))
    response = client.post("/api/chat", json={"species": "dog", "message": "Scratching."})
    assert response.status_code == 503
    assert response.json()["route"] == "contact_vet"
    assert response.json()["sources"] == []
    assert response.json()["reason"] != draft.reason


def test_model_cannot_ask_another_question_on_second_turn(client, use_provider):
    use_provider(CountingProvider(draft=ModelDraft(
        route="ask_followup", reason="More information is needed.",
        question="How old is your dog?", source_ids=[],
    )))
    response = client.post("/api/chat", json={
        "species": "dog", "message": "I am not sure.",
        "history": [{"role": "user", "content": "Scratching."}],
    })
    assert response.json()["route"] == "contact_vet"
    assert response.json()["question"] is None


def test_missing_key_does_not_disable_emergencies(monkeypatch):
    monkeypatch.setenv("TRIAGE_PROVIDER", "deepseek")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        emergency = client.post("/api/chat", json={"species": "cat", "message": "My cat cannot urinate."})
        ordinary = client.post("/api/chat", json={"species": "dog", "message": "Scratching."})
    assert emergency.status_code == 200
    assert emergency.json()["route"] == "emergency_now"
    assert ordinary.status_code == 503
    assert ordinary.json()["next_action"].startswith("Contact a veterinarian")


def test_application_logs_metadata_without_symptoms(client, caplog):
    message = "Fictional private symptom report."
    with caplog.at_level(logging.INFO, logger="uvicorn.error.pet_triage"):
        response = client.post("/api/chat", json={"species": "dog", "message": message})
    record = next(record for record in caplog.records if record.name == "uvicorn.error.pet_triage")
    metadata = json.loads(record.message)
    assert metadata["request_id"] == response.json()["request_id"]
    assert metadata["prompt_version"] == "baseline-a-deepseek-v1"
    assert message not in record.message
