"""Dense cosine retrieval. Models and indexes load once, without online downloads."""

from pathlib import Path
from threading import Lock
from typing import Any, Protocol

from backend.knowledge import (
    CARDS_PATH, EMBEDDING_MODEL, INDEX_DIR, MODEL_CACHE,
    IndexManifest, KnowledgeCard, SearchMatch, SearchResult, file_digest, load_cards,
)
from backend.schemas import Species


class RetrievalFailure(Exception):
    def __init__(self, kind: str):
        self.kind = kind
        super().__init__(kind)


class Retriever(Protocol):
    def search(self, query: str, species: Species, top_k: int = 3,
               region: str = "general") -> SearchResult: ...


class UnavailableRetriever:
    def __init__(self, kind: str):
        self.kind = kind

    def search(self, query: str, species: Species, top_k: int = 3,
               region: str = "general") -> SearchResult:
        raise RetrievalFailure(self.kind)


def rank_matches(cards: list[KnowledgeCard], scores: list[float], row_ids: list[int],
                 species: Species, region: str, top_k: int, min_score: float) -> list[SearchMatch]:
    """Filter all scored rows before taking top k; don't lose eligible matches."""
    matches = [
        SearchMatch(card=cards[row], score=float(score))
        for score, row in zip(scores, row_ids, strict=True)
        if 0 <= row < len(cards) and score >= min_score and cards[row].applies_to(species, region)
    ]
    matches.sort(key=lambda item: (-item.score, item.card.id))
    return matches[:top_k]


class DenseRetriever:
    def __init__(self, cards: list[KnowledgeCard], index: Any, encoder: Any,
                 manifest: IndexManifest):
        self.cards = cards
        self.index = index
        self.encoder = encoder
        self.manifest = manifest
        self._lock = Lock()

    def search(self, query: str, species: Species, top_k: int = 3,
               region: str = "general") -> SearchResult:
        if not 1 <= top_k <= 3:
            raise ValueError("top_k must be between 1 and 3")
        result = SearchResult(matches=[], model_id=self.manifest.model_id,
                              index_version=self.manifest.index_version, min_score=self.manifest.min_score)
        if species == "other" or not query.strip():
            return result
        import faiss
        import numpy as np

        with self._lock:
            vector = np.ascontiguousarray(self.encoder.encode(
                [query], convert_to_numpy=True, show_progress_bar=False,
            ), dtype="float32")
            if vector.shape != (1, self.manifest.dimension) or not np.isfinite(vector).all():
                raise RetrievalFailure("invalid_query_embedding")
            if np.linalg.norm(vector) == 0:
                return result
            faiss.normalize_L2(vector)
            # This tiny corpus is searched exhaustively before species filtering.
            scores, rows = self.index.search(vector, len(self.cards))
        result.matches = rank_matches(self.cards, scores[0].tolist(), rows[0].tolist(),
                                      species, region, top_k, self.manifest.min_score)
        return result


def read_manifest(cards_path: Path = CARDS_PATH, index_dir: Path = INDEX_DIR) -> tuple[list[KnowledgeCard], IndexManifest]:
    cards = load_cards(cards_path)
    manifest = IndexManifest.model_validate_json((index_dir / "manifest.json").read_text())
    if manifest.model_id != EMBEDDING_MODEL or manifest.corpus_sha256 != file_digest(cards_path):
        raise RetrievalFailure("stale_index")
    if manifest.card_ids != [card.id for card in cards]:
        raise RetrievalFailure("invalid_card_mapping")
    if manifest.index_sha256 != file_digest(index_dir / "cards.faiss"):
        raise RetrievalFailure("corrupt_index")
    return cards, manifest


def load_retriever(cards_path: Path = CARDS_PATH, index_dir: Path = INDEX_DIR) -> DenseRetriever:
    cards, manifest = read_manifest(cards_path, index_dir)
    # Match the builder's load order: PyTorch before FAISS avoids a macOS
    # native-library crash when encoding (facebookresearch/faiss#4273).
    from sentence_transformers import SentenceTransformer

    import faiss

    index = faiss.read_index(str(index_dir / "cards.faiss"))
    if index.d != manifest.dimension or index.ntotal != len(cards) or index.metric_type != faiss.METRIC_INNER_PRODUCT:
        raise RetrievalFailure("invalid_index_shape")
    # The build pins a concrete model revision. Startup must never download one.
    encoder = SentenceTransformer(
        manifest.model_id, revision=manifest.model_revision,
        cache_folder=str(MODEL_CACHE), local_files_only=True,
        trust_remote_code=False, device="cpu",
    )
    return DenseRetriever(cards, index, encoder, manifest)


def create_retriever() -> Retriever:
    try:
        return load_retriever()
    except FileNotFoundError:
        return UnavailableRetriever("index_not_built")
    except ImportError:
        return UnavailableRetriever("missing_retrieval_dependencies")
    except RetrievalFailure as error:
        return UnavailableRetriever(error.kind)
    except (OSError, ValueError, RuntimeError):
        return UnavailableRetriever("retrieval_setup_failed")
