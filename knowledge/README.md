# Knowledge corpus

`cards.jsonl` contains 14 original factual notes across emergency signs, suspected
ingestion, and preparation for veterinary contact. It contains no evaluation queries.
Each record has its own citation ID, species scope, topic, source title/URL,
review date, geographic scope, and reuse basis.

The FDA records paraphrase FDA-authored guidance. The
[FDA reuse policy](https://www.fda.gov/about-fda/about-website/website-policies)
permits reuse unless a page says otherwise. The linked guidance was checked for
page-specific attribution; third-party graphics, embedded videos, quoted case
reports, and brand artwork are not copied. Cornell records contain original factual
notes and links, without article wording or images. These checks are source checks,
not veterinary review or a claim of clinical validity.

`region=general` means the note contains no country-specific phone number, service
availability, or regulatory rule. The source organizations are based in the US.
No US poison-control telephone number is embedded in the corpus. A future
`region=US` card is excluded unless the search explicitly supplies that region.
The chat RAG path currently uses only `general` records.

Build the index from the project root:

```bash
uv run python -m backend.build_index
```

The first build downloads the public
[all-MiniLM-L6-v2 model](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)
into `.cache/embedding-models/`; no API key is needed. The concrete model revision
is saved in `index/manifest.json`. Documents and queries are L2-normalized, then
searched with FAISS `IndexFlatIP`, so the scores represent cosine similarity.
Species and region filters run before selecting the final three results.

`index/manifest.json` records the model, revision, vector dimension, row-to-card
mapping, corpus/index checksums, threshold, and index version. Startup uses local
files only, loads once, and rejects stale or mismatched artifacts. Rebuild and
restart the API after changing cards. The initial similarity cutoff, **0.40**, is
a provisional development setting, not a medical confidence threshold.

The seed encoder is intended for short English text and truncates inputs beyond
its model limit. Retrieval places the current message before prior user history;
long or complex case descriptions need separate development coverage. The full
request still reaches the triage rules and, when used, the generation model.

After a successful first download, rebuilding from the cache can be explicit:

```bash
uv run python -m backend.build_index --offline
```

## macOS build troubleshooting

The builder and API loader import SentenceTransformers/PyTorch before FAISS.
Reversing that order reproduced a native segmentation fault at `Batches: 0%`
on the project's macOS arm64 environment; see the related
[FAISS issue](https://github.com/facebookresearch/faiss/issues/4273).
The corrected order was verified with a real cached-model build and API search
in separate processes.

The PyTorch `Redirects are currently not supported in MacOs` note also appears on
successful builds. A `resource_tracker` leaked-semaphore warning appeared during
the failed process's shutdown; it did not mean the index had been saved. Check for
the final `Built 14 cards, dimension=384` message and `index/manifest.json`.
Restart the API after a successful build because it loads retrieval at startup.

## Development retrieval evaluation

Inspect actual retrieval on the separate synthetic development cases:

```bash
uv run python -m backend.evaluate_retrieval --output evaluation/retrieval-results.jsonl
```

This prints case-level results, mean Recall@3 over cases with gold cards, and the
no-match count for unsupported queries. Tune on development errors, then reserve
new cases for holdout evaluation. Do not report fabricated metrics or treat these
synthetic cases as medical validation.

The first recorded run found all gold cards in the top three for each of 13
eligible development cases (mean Recall@3 = 1.000). Only one of three unsupported
queries had no matches; insurance and tax queries retrieved unrelated cards above
the provisional cutoff. Generation must still check whether the evidence answers
the question. Results are saved in
[retrieval-results.jsonl](../evaluation/retrieval-results.jsonl).

The separate [card-removal check](../evaluation/card-removal-result.json) used a
temporary corpus without `prep_symptom_timeline` and rebuilt its index with the
same model revision and cutoff. The `symptom_notes` query changed from the target
card to no matches, and triage returned its insufficient-evidence fallback with
zero generation calls. This checks one case; other removals can leave related but
insufficient cards and therefore still require the generation support check.
