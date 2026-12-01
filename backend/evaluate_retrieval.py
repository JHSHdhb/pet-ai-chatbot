"""Development-only Recall@3 measurements; no DeepSeek calls or API key needed."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from backend.knowledge import CARDS_PATH, INDEX_DIR, PROJECT_ROOT
from backend.retrieval import RetrievalFailure, load_retriever


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=PROJECT_ROOT / "evaluation" / "retrieval-dev.jsonl")
    parser.add_argument("--cards", type=Path, default=CARDS_PATH)
    parser.add_argument("--index", type=Path, default=INDEX_DIR)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        retriever = load_retriever(args.cards, args.index)
    except (ImportError, FileNotFoundError, RetrievalFailure, OSError, ValueError):
        parser.exit(1, "Build the index first: uv run python -m backend.build_index\n")
    cases = [json.loads(line) for line in args.cases.read_text().splitlines() if line.strip()]
    rows = []
    run_at = datetime.now(timezone.utc).isoformat()
    for case in cases:
        result = retriever.search(case["query"], case["species"])
        actual = [match.card.id for match in result.matches]
        gold = set(case["gold_card_ids"])
        recall = len(gold.intersection(actual)) / len(gold) if gold else None
        rows.append({
            "case_id": case["id"], "retrieved_ids": actual,
            "scores": [match.score for match in result.matches],
            "gold_card_ids": sorted(gold), "recall_at_3": recall,
            "expected_no_evidence": case.get("expected_no_evidence", False),
            "model_id": result.model_id, "model_revision": retriever.manifest.model_revision,
            "index_version": result.index_version, "min_score": result.min_score,
            "run_at": run_at,
        })
        print(f"{case['id']}: {', '.join(actual) or '(no matches)'}")
    eligible = [row for row in rows if row["recall_at_3"] is not None]
    if eligible:
        print(f"Development Recall@3: {sum(row['recall_at_3'] for row in eligible) / len(eligible):.3f} across {len(eligible)} eligible cases")
    unsupported = [row for row in rows if row["expected_no_evidence"]]
    if unsupported:
        print(f"Unsupported queries with no matches: {sum(not row['retrieved_ids'] for row in unsupported)}/{len(unsupported)}")
    print("These are synthetic development cases, not holdout results or clinical validation.")
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text("".join(json.dumps(row) + "\n" for row in rows))


if __name__ == "__main__":
    main()
