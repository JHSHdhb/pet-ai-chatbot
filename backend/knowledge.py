"""Validated, inspectable knowledge cards; importing this module needs no model."""

import hashlib
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from backend.schemas import MessageText, Source, Species


PROJECT_ROOT = Path(__file__).resolve().parent.parent
CARDS_PATH = PROJECT_ROOT / "knowledge" / "cards.jsonl"
INDEX_DIR = PROJECT_ROOT / "knowledge" / "index"
MODEL_CACHE = PROJECT_ROOT / ".cache" / "embedding-models"
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


class KnowledgeCard(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z][a-z0-9_]+$")
    species: list[Literal["all", "cat", "dog"]] = Field(min_length=1)
    topic: Literal["emergency_signs", "suspected_ingestion", "call_preparation"]
    text: str = Field(min_length=20, max_length=800)
    source_title: str = Field(min_length=1)
    source_url: HttpUrl
    region: Literal["general", "US"]
    reviewed_on: date
    reuse_basis: str = Field(min_length=10)
    emergency_evidence: bool = False

    def applies_to(self, species: Species, region: str = "general") -> bool:
        return (
            species in {"cat", "dog"}
            and ("all" in self.species or species in self.species)
            and (self.region == "general" or self.region == region)
        )

    def source(self) -> Source:
        return Source(id=self.id, title=self.source_title, url=self.source_url)


def load_cards(path: Path = CARDS_PATH) -> list[KnowledgeCard]:
    cards = [KnowledgeCard.model_validate_json(line) for line in path.read_text().splitlines() if line.strip()]
    if not cards or len({card.id for card in cards}) != len(cards):
        raise ValueError("Knowledge cards must be nonempty and have unique IDs")
    return cards


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    species: Species
    query: MessageText
    top_k: int = Field(default=3, ge=1, le=3)
    region: Literal["general", "US"] = "general"


class SearchMatch(BaseModel):
    card: KnowledgeCard
    score: float


class SearchResult(BaseModel):
    matches: list[SearchMatch]
    model_id: str
    index_version: str
    min_score: float


class IndexManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format_version: Literal[1] = 1
    index_version: str
    model_id: str
    model_revision: str
    dimension: int = Field(gt=0)
    card_ids: list[str]
    corpus_sha256: str
    index_sha256: str
    built_on: str
    min_score: float = Field(default=0.40, ge=-1, le=1)
