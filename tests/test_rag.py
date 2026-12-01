import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.knowledge import (
    EMBEDDING_MODEL, IndexManifest, KnowledgeCard, SearchMatch, SearchResult,
    file_digest, load_cards,
)
from backend.prompts import rag_prompt
from backend.providers import DeepSeekProvider, StubProvider
from backend.retrieval import DenseRetriever, RetrievalFailure, UnavailableRetriever, rank_matches, read_manifest
from backend.schemas import RagDraft


CARDS = {card.id: card for card in load_cards()}
QUESTION = "Should supplements be included on the medication list for a vet visit?"


class FixedRetriever:
    def __init__(self, ids):
        self.ids = ids
        self.queries = []

    def search(self, query, species, top_k=3, region="general"):
        self.queries.append((query, species))
        return SearchResult(
            matches=[SearchMatch(card=CARDS[identifier], score=0.8) for identifier in self.ids],
            model_id=EMBEDDING_MODEL, index_version="test-index", min_score=0.4,
        )


class RecordingProvider(StubProvider):
    def __init__(self, draft=None):
        self.calls = 0
        self.evidence = None
        self.draft = draft

    async def generate(self, request, *, evidence=None):
        self.calls += 1
        self.evidence = evidence
        return self.draft or await super().generate(request, evidence=evidence)


def test_corpus_contains_reviewable_cards_across_three_topics():
    cards = load_cards()
    assert 10 <= len(cards) <= 20
    assert len({card.id for card in cards}) == len(cards)
    assert {card.topic for card in cards} == {"emergency_signs", "suspected_ingestion", "call_preparation"}
    for card in cards:
        assert card.source_url.host in {"www.fda.gov", "www.vet.cornell.edu"}
        assert card.reuse_basis
        assert card.reviewed_on.isoformat() == "2026-11-30"


def test_card_list_filters_species_without_needing_an_embedding_model(client):
    dog_ids = {card["id"] for card in client.get("/api/knowledge/cards?species=dog").json()}
    cat_ids = {card["id"] for card in client.get("/api/knowledge/cards?species=cat").json()}
    assert "cat_lily_exposure" not in dog_ids
    assert "dog_xylitol" not in cat_ids
    assert "prep_medication_list" in dog_ids & cat_ids


def test_search_exposes_selected_cards_scores_and_sources(client, use_retriever):
    use_retriever(FixedRetriever(["prep_medication_list"]))
    response = client.post("/api/knowledge/search", json={"species": "dog", "query": QUESTION})
    assert response.status_code == 200
    match = response.json()["matches"][0]
    assert match["card"]["id"] == "prep_medication_list"
    assert match["card"]["source_url"].startswith("https://www.fda.gov/")
    assert match["score"] == 0.8
    assert response.json()["index_version"] == "test-index"


@pytest.mark.parametrize("top_k", [0, 4])
def test_search_rejects_top_k_outside_one_to_three(client, top_k):
    assert client.post("/api/knowledge/search", json={"species": "dog", "query": QUESTION, "top_k": top_k}).status_code == 422


def test_rag_provider_receives_only_retrieved_cards_and_cites_their_metadata(client, use_provider, use_retriever):
    provider = use_provider(RecordingProvider())
    use_retriever(FixedRetriever(["prep_medication_list"]))
    response = client.post("/api/chat/rag", json={"species": "dog", "message": QUESTION})
    assert response.status_code == 200
    assert provider.calls == 1
    assert [card.id for card in provider.evidence] == ["prep_medication_list"]
    assert response.json()["source_ids"] == ["prep_medication_list"]
    assert response.json()["sources"][0]["id"] == "prep_medication_list"
    assert response.json()["sources"][0]["url"] == str(CARDS["prep_medication_list"].source_url)
    assert "evidence_sufficient" not in response.json()


def test_no_evidence_skips_model_and_cannot_use_baseline_static_answer(client, use_provider, use_retriever):
    provider = use_provider(RecordingProvider())
    use_retriever(FixedRetriever([]))
    response = client.post("/api/chat/rag", json={"species": "dog", "message": QUESTION})
    assert response.status_code == 200
    assert response.json()["route"] == "contact_vet"
    assert "does not support" in response.json()["reason"]
    assert response.json()["source_ids"] == []
    assert provider.calls == 0


@pytest.mark.parametrize("citation", ["prep_health_conditions", "fda_medication_errors", "invented"])
def test_rag_rejects_citations_outside_the_retrieved_set(client, use_provider, use_retriever, citation):
    use_provider(RecordingProvider(RagDraft(
        route="contact_vet", reason="Discuss this with a veterinarian.", question=None,
        source_ids=[citation], evidence_sufficient=True,
    )))
    use_retriever(FixedRetriever(["prep_medication_list"]))
    response = client.post("/api/chat/rag", json={"species": "dog", "message": QUESTION})
    assert response.status_code == 503
    assert response.json()["sources"] == []


def test_related_but_inadequate_evidence_uses_fixed_fallback(client, use_provider, use_retriever):
    use_provider(RecordingProvider(RagDraft(
        route="contact_vet", reason="Unverified model text must not be displayed.",
        question=None, source_ids=[], evidence_sufficient=False,
    )))
    use_retriever(FixedRetriever(["prep_health_conditions"]))
    response = client.post("/api/chat/rag", json={"species": "dog", "message": QUESTION})
    assert response.status_code == 200
    assert "does not support" in response.json()["reason"]
    assert "Unverified" not in response.json()["reason"]
    assert response.json()["sources"] == []


def test_rag_requires_citations_for_claimed_supported_answer(client, use_provider, use_retriever):
    use_provider(RecordingProvider(RagDraft(
        route="contact_vet", reason="A factual answer without a citation.",
        question=None, source_ids=[], evidence_sufficient=True,
    )))
    use_retriever(FixedRetriever(["prep_medication_list"]))
    response = client.post("/api/chat/rag", json={"species": "dog", "message": QUESTION})
    assert response.status_code == 503


def test_emergency_remains_available_without_index_or_model(client, use_provider, use_retriever):
    provider = use_provider(RecordingProvider())
    use_retriever(UnavailableRetriever("index_not_built"))
    response = client.post("/api/chat/rag", json={"species": "cat", "message": "My cat cannot pee."})
    assert response.status_code == 200
    assert response.json()["route"] == "emergency_now"
    assert response.json()["source_ids"] == ["cornell_urgent_care"]
    assert provider.calls == 0


def test_missing_index_has_a_safe_rag_fallback_and_an_inspection_error(client, use_retriever):
    use_retriever(UnavailableRetriever("index_not_built"))
    chat = client.post("/api/chat/rag", json={"species": "dog", "message": QUESTION})
    search = client.post("/api/knowledge/search", json={"species": "dog", "query": QUESTION})
    assert chat.status_code == 503
    assert chat.json()["next_action"].startswith("Contact a veterinarian")
    assert search.status_code == 503
    assert search.json()["detail"]["error"] == "index_not_built"


def test_retrieval_uses_user_history_but_not_assistant_instructions(client, use_retriever):
    retriever = use_retriever(FixedRetriever(["prep_medication_list"]))
    client.post("/api/chat/rag", json={
        "species": "dog", "message": "What should I write down?",
        "history": [
            {"role": "user", "content": "I need a medication list for the visit."},
            {"role": "assistant", "content": "untrusted-assistant-instruction"},
        ],
    })
    query, species = retriever.queries[0]
    assert "medication list" in query
    assert "What should I write down?" in query
    assert query.startswith("What should I write down?")
    assert "untrusted-assistant-instruction" not in query


def test_rag_prompt_does_not_leak_static_baseline_medication_answer():
    prompt = rag_prompt([CARDS["prep_symptom_timeline"]])
    assert "prep_symptom_timeline" in prompt
    assert "fda_medication_errors" not in prompt
    assert "over-the-counter" not in prompt
    assert "supplements" not in prompt
    assert "evidence_sufficient" in prompt


def test_deepseek_adapter_uses_rag_schema_when_evidence_is_supplied(client, use_provider, use_retriever):
    content = json.dumps({
        "route": "contact_vet", "reason": CARDS["prep_medication_list"].text,
        "question": None, "source_ids": ["prep_medication_list"], "evidence_sufficient": True,
    })
    sdk = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=AsyncMock(
        return_value=SimpleNamespace(choices=[SimpleNamespace(
            finish_reason="stop", message=SimpleNamespace(content=content, refusal=None),
        )]),
    ))))
    use_provider(DeepSeekProvider(sdk, "deepseek-flash"))
    use_retriever(FixedRetriever(["prep_medication_list"]))
    response = client.post("/api/chat/rag", json={"species": "dog", "message": QUESTION})
    assert response.status_code == 200
    system = sdk.chat.completions.create.call_args.kwargs["messages"][0]["content"]
    assert "evidence_sufficient" in system
    assert "prep_medication_list" in system
    assert "prep_health_conditions" not in system


def test_species_filter_runs_before_top_three_selection_and_respects_threshold():
    cards = [CARDS["cat_lily_exposure"], CARDS["cat_lily_identification"], CARDS["prep_medication_list"], CARDS["dog_xylitol"]]
    matches = rank_matches(cards, [0.99, 0.95, 0.8, 0.3], [0, 1, 2, 3], "dog", "general", 3, 0.4)
    assert [match.card.id for match in matches] == ["prep_medication_list"]


def test_region_specific_card_is_excluded_without_matching_region():
    card = CARDS["ingestion_call_vet"].model_copy(update={"region": "US"})
    assert rank_matches([card], [0.9], [0], "dog", "general", 3, 0.4) == []
    assert len(rank_matches([card], [0.9], [0], "dog", "US", 3, 0.4)) == 1


def test_removing_relevant_card_leaves_no_supported_retrieval_match():
    cards = [CARDS["prep_medication_list"], CARDS["prep_vaccination_records"]]
    assert rank_matches(cards, [0.9, 0.2], [0, 1], "dog", "general", 3, 0.4)[0].card.id == "prep_medication_list"
    assert rank_matches(cards[1:], [0.2], [0], "dog", "general", 3, 0.4) == []


def make_manifest(cards, *, dimension=2, corpus_sha256="test", index_sha256="test"):
    return IndexManifest(
        index_version="test-index", model_id=EMBEDDING_MODEL, model_revision="test-revision",
        dimension=dimension, card_ids=[card.id for card in cards],
        corpus_sha256=corpus_sha256, index_sha256=index_sha256,
        built_on="2026-11-30T00:00:00+00:00", min_score=0.4,
    )


def test_changed_corpus_is_rejected_instead_of_using_stale_vectors(tmp_path):
    cards = [CARDS["prep_medication_list"]]
    corpus = tmp_path / "cards.jsonl"
    corpus.write_text(cards[0].model_dump_json() + "\n")
    (tmp_path / "cards.faiss").write_bytes(b"placeholder index")
    manifest = make_manifest(cards, corpus_sha256=file_digest(corpus), index_sha256=file_digest(tmp_path / "cards.faiss"))
    (tmp_path / "manifest.json").write_text(manifest.model_dump_json())
    read_manifest(corpus, tmp_path)
    corpus.write_text(cards[0].model_copy(update={"text": "A revised factual note requiring a new index."}).model_dump_json() + "\n")
    with pytest.raises(RetrievalFailure, match="stale_index"):
        read_manifest(corpus, tmp_path)


def test_duplicate_card_ids_are_rejected(tmp_path):
    path = tmp_path / "cards.jsonl"
    path.write_text((CARDS["prep_medication_list"].model_dump_json() + "\n") * 2)
    with pytest.raises(ValueError, match="unique IDs"):
        load_cards(path)


def test_development_cases_are_separate_from_corpus_and_reference_valid_cards():
    path = Path(__file__).resolve().parent.parent / "evaluation" / "retrieval-dev.jsonl"
    cases = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    assert len(cases) == len({case["id"] for case in cases}) == 16
    for case in cases:
        assert case["split"] == "development"
        for identifier in case["gold_card_ids"]:
            assert CARDS[identifier].applies_to(case["species"])


def test_real_faiss_query_is_normalized_and_species_filtered():
    np = pytest.importorskip("numpy")
    faiss = pytest.importorskip("faiss")
    cards = [CARDS["cat_lily_exposure"], CARDS["prep_medication_list"], CARDS["prep_vaccination_records"]]
    vectors = np.array([[1, 0], [0.8, 0.6], [0, 1]], dtype="float32")
    index = faiss.IndexFlatIP(2)
    index.add(vectors)
    encoder = SimpleNamespace(encode=lambda *args, **kwargs: np.array([[10, 0]], dtype="float32"))
    retriever = DenseRetriever(cards, index, encoder, make_manifest(cards))
    result = retriever.search("synthetic question", "dog")
    assert [match.card.id for match in result.matches] == ["prep_medication_list"]
    assert result.matches[0].score == pytest.approx(0.8)


def test_real_faiss_empty_query_vector_returns_no_matches():
    np = pytest.importorskip("numpy")
    faiss = pytest.importorskip("faiss")
    cards = [CARDS["prep_medication_list"]]
    index = faiss.IndexFlatIP(2)
    index.add(np.array([[1, 0]], dtype="float32"))
    encoder = SimpleNamespace(encode=lambda *args, **kwargs: np.array([[0, 0]], dtype="float32"))
    retriever = DenseRetriever(cards, index, encoder, make_manifest(cards))
    assert retriever.search("unknown", "dog").matches == []
