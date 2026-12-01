"""Build offline embeddings: uv run python -m backend.build_index."""

import argparse
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from backend.knowledge import (
    CARDS_PATH, EMBEDDING_MODEL, INDEX_DIR, MODEL_CACHE,
    IndexManifest, file_digest, load_cards,
)


def build_index(cards_path: Path = CARDS_PATH, index_dir: Path = INDEX_DIR,
                *, revision: str = "main", min_score: float = 0.40,
                offline: bool = False) -> IndexManifest:
    # Load the PyTorch-backed encoder before FAISS. The reverse order can
    # segfault during CPU encoding on macOS (facebookresearch/faiss#4273).
    from sentence_transformers import SentenceTransformer

    import faiss
    import numpy as np
    from huggingface_hub import snapshot_download

    corpus_hash = file_digest(cards_path)
    cards = load_cards(cards_path)
    snapshot = Path(snapshot_download(
        EMBEDDING_MODEL, revision=revision, cache_dir=str(MODEL_CACHE), token=False,
        local_files_only=offline,
        allow_patterns=["*.json", "model.safetensors", "vocab.txt", "README.md", "LICENSE"],
    ))
    resolved_revision = snapshot.name
    encoder = SentenceTransformer(str(snapshot), local_files_only=True, trust_remote_code=False, device="cpu")
    vectors = np.ascontiguousarray(encoder.encode(
        [card.text for card in cards], convert_to_numpy=True, show_progress_bar=True,
    ), dtype="float32")
    if vectors.ndim != 2 or vectors.shape[0] != len(cards) or not np.isfinite(vectors).all():
        raise ValueError("Invalid document embeddings")
    if np.any(np.linalg.norm(vectors, axis=1) == 0):
        raise ValueError("Document embeddings must not be zero vectors")
    faiss.normalize_L2(vectors)
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    if file_digest(cards_path) != corpus_hash:
        raise ValueError("Knowledge cards changed during the build; run it again")
    index_dir.mkdir(parents=True, exist_ok=True)
    temporary_index = index_dir / "cards.faiss.tmp"
    faiss.write_index(index, str(temporary_index))
    index_hash = file_digest(temporary_index)
    version = hashlib.sha256(f"{corpus_hash}:{EMBEDDING_MODEL}:{resolved_revision}:{min_score}".encode()).hexdigest()[:16]
    manifest = IndexManifest(
        index_version=version, model_id=EMBEDDING_MODEL, model_revision=resolved_revision,
        dimension=vectors.shape[1], card_ids=[card.id for card in cards],
        corpus_sha256=corpus_hash, index_sha256=index_hash,
        built_on=datetime.now(timezone.utc).isoformat(), min_score=min_score,
    )
    temporary_manifest = index_dir / "manifest.json.tmp"
    temporary_manifest.write_text(manifest.model_dump_json(indent=2) + "\n")
    temporary_index.replace(index_dir / "cards.faiss")
    temporary_manifest.replace(index_dir / "manifest.json")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cards", type=Path, default=CARDS_PATH)
    parser.add_argument("--output", type=Path, default=INDEX_DIR)
    parser.add_argument("--revision", default="main")
    parser.add_argument("--min-score", type=float, default=0.40)
    parser.add_argument("--offline", action="store_true", help="Use an already cached model snapshot without network access")
    args = parser.parse_args()
    if not -1 <= args.min_score <= 1:
        parser.error("--min-score must be between -1 and 1")
    try:
        manifest = build_index(args.cards, args.output, revision=args.revision,
                               min_score=args.min_score, offline=args.offline)
    except ImportError:
        parser.exit(1, "Install sentence-transformers, faiss-cpu, and numpy before building the index.\n")
    print(f"Built {len(manifest.card_ids)} cards, dimension={manifest.dimension}, index={manifest.index_version}")
    print(f"Model: {manifest.model_id} @ {manifest.model_revision}")
    print("Restart the API to load the new index.")


if __name__ == "__main__":
    main()
