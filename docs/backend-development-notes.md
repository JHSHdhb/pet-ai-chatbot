# Backend development notes

Operational instructions and verification history, moved from the project README.
Run the commands below from the project root.

A backend-first portfolio project following [the project plan](../Pet-Triage-Plan-EN.md).
**Phase 4 implementation:** validated SSE over the existing DeepSeek RAG service,
alongside the JSON baseline and RAG endpoints. Emergency rules, one-follow-up
handling, retrieval, and final-answer validation are shared by these paths.
Use synthetic English cases for cats and dogs. This is not a clinical triage tool.

## Start locally

This project uses Python 3.13 and `uv`. From the project root:

```bash
uv sync --locked
uv run uvicorn backend.main:app --reload
```

Open <http://127.0.0.1:8000/docs>, expand `POST /api/chat`, and click **Try it out**.
The request **Examples** selector contains six walkthroughs:

| Example | Expected route | What to inspect |
| --- | --- | --- |
| 1. Clear emergency | `emergency_now` | Immediate action and Cornell source; no model call |
| 2. Unclear symptoms | `ask_followup` | One question in `question` |
| 3. Still unclear | `contact_vet` | No further question |
| 4. Possible emergency | `ask_followup` | Contact an emergency veterinarian before answering |
| 5. No urine confirmed | `emergency_now` | The previous description and question give context to `No.` |
| 6. Medication list | `contact_vet` | Prescription medicines, OTC products, supplements, and FDA source |

After clicking **Execute**, inspect **Server response → Code** and **Response body**.
The `Successful Response` label further down describes the schema; it is not the
result of a request. `GET /health` returns `200` with `{"status":"ok"}`.

The default provider is `stub`: examples work without an API key or network access.
The stub recognizes only the exact medication-list fixture for its FDA answer;
other model-eligible requests receive a fixed veterinary-contact response.

## Phase 3: build and inspect retrieval

DeepSeek still generates the answer. A separate local text-embedding model finds
relevant cards; it needs no additional API key. Sync the locked dependencies
from a terminal with PyPI access, then build the index:

```bash
uv sync --locked
uv run python -m backend.build_index
```

The first build downloads the public MiniLM embedding model. It writes a FAISS
index and a manifest under `knowledge/index/`; the model cache is under `.cache/`.
Both generated directories are ignored by Git. Once the build succeeds, stop the
old server with Ctrl+C and restart it:

```bash
uv run --env-file .env uvicorn backend.main:app --reload
```

A successful build prints `Built 14 cards, dimension=384` and the index version.
`Loading weights: 100%` alone does not mean the index is ready. If the API reports
`index_not_built`, complete the build and restart the server. See
[macOS troubleshooting](../knowledge/README.md#macos-build-troubleshooting) if encoding
stops at `Batches: 0%`.

Use these endpoints in `/docs`:

1. **GET `/api/knowledge/cards`**: inspect the source-backed cards for a species.
2. **POST `/api/knowledge/search`**, example 1: inspect the top three medication-list
   matches, their cosine scores, factual text, and source links. This makes no
   DeepSeek call. Scores are retrieval similarity, not medical confidence.
3. **POST `/api/chat/rag`**, example 6: run the same medication-list question through
   retrieval and DeepSeek. Expect citations to card IDs such as
   `prep_medication_list`; the server resolves the corresponding title and URL.
4. Compare with **POST `/api/chat`**, example 6, which remains the Phase 2 baseline.
5. Try RAG example 8 for a question outside this corpus. The insufficient-evidence
   branch returns `contact_vet` without invented facts or sources.

The corpus contains 14 cards across emergency signs, suspected ingestion, and
veterinary-contact preparation. All are original factual notes with source links,
species scope, reuse basis, and review dates. See [knowledge/README.md](../knowledge/README.md)
for source handling, index metadata, and the development evaluation command.

The index uses normalized vectors and FAISS `IndexFlatIP`, with species/region
filtering before selecting up to three matches. Startup loads the pinned model
revision and index from local files only. Corpus and index checksums detect stale
artifacts. Rebuild and restart after changing the cards. The starting cutoff of
0.40 is provisional and must be checked on the separate development cases.

The RAG prompt contains only the retrieved reference cards and a neutral JSON
example; it does not inherit the baseline's static medication facts. The model
must say whether the evidence supports its answer and cite retrieved card IDs.
The server enforces that citation subset. No results, or a model-declared lack of
support, produces a fixed veterinary-contact response. A missing index or model
produces HTTP 503 with the same contact fallback. Covered clear emergencies bypass
both retrieval and generation even when setup is incomplete.

The offline stub echoes the first retrieved card for plumbing demonstrations;
it is not a semantic support or answer-quality evaluator. Automated checks cover
missing evidence and citation boundaries with controlled fixtures. A cached-model
integration check also verifies the medication-list lookup and stub RAG response
through the API. The initial 16-case retrieval run and one real-embedding
card-removal check are recorded below. Threshold tuning and separate holdout
evaluation remain pending. No relevance or latency improvement is claimed yet.

## Phase 4: streaming and cancellation

`POST /api/chat/stream` accepts the same body as `/api/chat/rag` and returns
`text/event-stream`. It reuses the same triage service and retrieval index.
Restart the server with your existing DeepSeek configuration:

```bash
uv run --env-file .env uvicorn backend.main:app --reload
```

From another terminal, use `curl -N` to observe frames as they arrive:

```bash
curl -N --max-time 35 http://127.0.0.1:8000/api/chat/stream \
  -H 'Accept: text/event-stream' \
  -H 'Content-Type: application/json' \
  -d '{"species":"dog","message":"Should supplements be included on the medication list for a vet visit?","history":[]}'
```

Each frame has an `id`, an `event` name, and one JSON `data` field, followed by a
blank line. The ID is `<request_id>:<sequence>`; the same request ID appears in
every payload and in `X-Request-ID`.

| Event | JSON payload | Client behavior |
| --- | --- | --- |
| `section` | `request_id`, `next_action`, `source_ids`, `sources` | Show this established action immediately. It is not the complete assessment. |
| `status` | `request_id`, `stage` (`retrieving` or `generating`) | Show progress without treating it as an answer. |
| `final` | The existing `ChatResponse` fields | Display the validated answer, question, and resolved citations; finish this request. |
| `error` | `ChatResponse` fields plus a bounded `error_type` | Keep the contact guidance, show the fallback, and finish this request. |

Clear rule-covered emergencies produce their emergency action and a `final`
without retrieval or generation. Other model-eligible requests first receive the
server's contact-veterinarian action, then retrieval/generation progress, then a
validated terminal response. The early contact action does not classify urgency
or assert that a retrieved card answers the question. If the validated result
requires immediate emergency care, another `section` upgrades the action before
`final`. A UI must keep any established emergency action visible.

DeepSeek is called with `stream=true`. Its content deltas are buffered privately
until a complete response with `finish_reason=stop` can be parsed and checked.
Malformed or incomplete JSON, interrupted upstream streams, invalid citations,
and conflicting content cannot appear in a user-facing section. This version
streams established actions and progress early; it does not display raw model
tokens or replay a finished answer character by character. See
[DeepSeek's streaming contract](https://api-docs.deepseek.com/api/create-chat-completion/)
and [FastAPI's SSE documentation](https://fastapi.tiangolo.com/tutorial/server-sent-events/).

HTTP **200** opens an SSE connection; success requires its terminal **`final`**
event. Failures after headers are sent use **`error`**, including provider timeout
and missing index. Invalid request bodies still return ordinary JSON **422** before
the connection opens. Every completed connection has exactly one terminal event;
a disconnected connection may have none. EOF without a terminal event means the
request was interrupted. Do not automatically retry or infer a successful answer.
There is no stream resumption or replay via `Last-Event-ID`.

While generation is pending, press **Ctrl+C** in the curl terminal to disconnect.
The server cancels that request and closes its upstream response while retaining
the shared provider client for other requests. A local embedding computation
already running in a thread can finish after cancellation; generation will not
start for the cancelled request. Retrieval and generation deadlines remain 5 and
20 seconds. A blocked client write times out after 10 seconds, and idle streams
send comment-only keepalives every 5 seconds. The event queue and upstream text
buffer are bounded. `Cache-Control: no-cache, no-transform` and
`X-Accel-Buffering: no` request unbuffered delivery from compatible intermediaries.

To check the emergency path, run the same command with this body:

```json
{"species":"cat","message":"My cat cannot pee.","history":[]}
```

Inspect the `section` for the immediate emergency action and `final` for the
Cornell citation. The ordinary medication example should finish with the
`prep_medication_list` citation. Provider failures, timeouts, cancellation, slow
clients, and five simultaneous streams are exercised offline by:

```bash
uv run python -m pytest -q tests/test_streaming.py tests/test_provider_stream.py
```

## Phase 5: Mallow web UI

The React UI lives in `frontend/` and uses only `POST /api/chat/stream`. See
[frontend/README.md](../frontend/README.md) for setup and a walkthrough. It shows the
server's early `section` action, a progress row driven by `status` events, and the
validated `final` (or `error`) answer with resolved citations. Emergency actions stay
pinned until a new case. Stop aborts the fetch, and the server logs
`stream_disconnected`. Failed or interrupted streams show veterinary-contact guidance
and are never retried automatically.

With the offline stub, a stream finishes almost at once. For demos, set
`STUB_STREAM_DELAY_SECONDS` (a number from 0 to 10, default 0). The stub then waits
that long before its streamed draft. The non-streaming endpoints and DeepSeek are
unaffected, and other values fail at startup:

```bash
STUB_STREAM_DELAY_SECONDS=2 uv run uvicorn backend.main:app --reload
```

**Browser walkthrough passed on 2026-11-30** against the stub backend (delay 2 s)
through the Vite proxy: emergency case, vague two-turn case, medication-list case with
the FDA citation, Stop during generation, New case mid-stream, reload, and 390/360 px
layouts. Screenshots are in `design/screens/`. A DeepSeek-backed browser run has not
been recorded.

## Run a real DeepSeek call

Install the locked dependencies if needed:

```bash
uv sync --locked
```

The `openai` package is the compatible client library used to call DeepSeek.
Requests are sent to **https://api.deepseek.com** with a **DeepSeek key**.
See [DeepSeek's official first-call guide](https://api-docs.deepseek.com/).

Put real credentials only in the ignored `.env` file. If `.env` already exists,
edit it directly; otherwise copy `.env.example` first. The template stays blank.

```dotenv
TRIAGE_PROVIDER=deepseek
DEEPSEEK_API_KEY=your-deepseek-api-key
DEEPSEEK_MODEL=deepseek-flash
```

`DEEPSEEK_MODEL` can select a supported DeepSeek model. The default follows the
[current official model names](https://api-docs.deepseek.com/quick_start/pricing/).
The old `deepseek-chat` and `deepseek-reasoner` names were scheduled for retirement
on 2026-07-24 in the
[DeepSeek changelog](https://api-docs.deepseek.com/updates/?release=releasing-the-full-suite-of-application-apis).
The legacy provider spelling `deepseek-ai` is accepted, but use `deepseek` in new configuration.

Stop the old server with **Ctrl+C**, then start it with `.env` explicitly loaded:

```bash
uv run --env-file .env uvicorn backend.main:app --reload
```

Run **example 6** in `/docs`. With `TRIAGE_PROVIDER=deepseek`, this sends a real,
potentially billable request to DeepSeek. The server logs provider `deepseek`,
model, prompt version, request ID, route, duration, and a bounded error category.
It does not log symptoms or keys. Confirm HTTP 200 and the FDA citation.

The adapter uses async Chat Completions with `response_format={"type":"json_object"}`,
a JSON schema and example in the prompt, and local Pydantic validation. JSON mode
alone does not enforce the schema. Blank content, malformed JSON, missing fields,
and invalid routes are rejected. See
[DeepSeek JSON Output](https://api-docs.deepseek.com/guides/json_mode).

Requests have a 1,200-token output limit, thinking disabled, no automatic retries,
and a 20-second service deadline. The SDK client is reused for the application
lifetime and closed on shutdown. Unsupported response parameters are not sent.

Missing credentials, connection failures, timeouts, refusals, truncated responses,
unknown citations, and rejected model content produce **HTTP 503** with the same
response shape and a veterinary-contact fallback. Log categories distinguish
`provider_connection`, `provider_authentication`, `provider_balance`,
`provider_rate_limit`, and `provider_request_error` without printing upstream details.
Clear emergencies covered by the server rules remain independent of DeepSeek.
To return to offline mode, set `TRIAGE_PROVIDER=stub` and restart the server.

## Validation status

```bash
uv run python -m pytest -q
```

**172 backend tests pass with the retrieval dependencies and cached model installed.**
Tests block socket connections and use the stub or controlled provider responses.
The native runtime test builds an index and starts the API in separate fresh
processes, using the cached model without downloads; it skips if the model is not
cached. They cover:

- Current, past, negated, and ambiguous examples for the covered rules.
- Emergency routing with zero provider calls, even when the provider fails.
- One follow-up, short contextual replies, and escalation on the second turn.
- Ordinary provider calls and server-owned citation resolution.
- Timeouts, cancellation, refusal, incomplete output, and invalid model content.
- Input limits, history ordering, request IDs, and logs without symptom text.

The DeepSeek SDK is tested with a mock HTTP transport that checks the DeepSeek
host, authentication header, Chat Completions payload, JSON parsing, and error
handling. These automated tests make no network calls.

**Manual acceptance passed on 2026-11-30.** The user ran example 6 through the
locally configured server and shared the actual HTTP 200 response. It returned
`route=contact_vet`, `question=null`, the required prescription/OTC/supplement
points, and the resolved `fda_medication_errors` citation. The body and
`X-Request-ID` header matched: `817b31f6-02c5-43c2-8e0a-39547b383398`.
This is user-reported end-to-end evidence; the assistant execution sandbox itself
cannot resolve `api.deepseek.com`. The response does not expose the upstream
model ID; provider/model metadata remain in the local server log.

**Phase 3 local retrieval verified on 2026-11-30.** After the user installed the
dependencies and downloaded the model, a macOS encoding crash was reproduced and
fixed by loading SentenceTransformers/PyTorch before FAISS in both the builder and
API loader. The cached model built 14 vectors with 384 dimensions. The fresh-process
API test returned HTTP 200, retrieved `prep_medication_list` first, and returned the
same citation through RAG with the stub provider.

**Manual RAG response checks passed on 2026-11-30 (user-reported).** The user shared
the medication-list search results, with `prep_medication_list` first at cosine
similarity 0.795466. RAG example 6 answered the supplements question and resolved
that card's FDA citation (request `e44ddad5-4228-43ec-8779-afdcc8747558`). Example 8
returned the fixed insufficient-evidence reason, `contact_vet`, no question, and
empty citation lists (request `f0bf8264-6d3a-4a8e-a338-952146c2ac3e`). These are
response-body checks from the locally configured server; provider/model metadata
remain in its logs.

**Initial retrieval development evaluation:** all required gold cards appeared
in the top three for each of 13 eligible cases (mean Recall@3 = 1.000). Of three
unsupported queries, only one returned no matches: insurance and tax questions
still retrieved unrelated cards above the 0.40 cutoff. Similarity alone therefore
does not establish answer support. The manually checked insurance response above
confirms the evidence-insufficiency fallback for that one query; the tax generation
case is not yet manually verified. See the
[case-level results](../evaluation/retrieval-results.jsonl).

**Card-removal acceptance check passed:** a temporary corpus omitted
`prep_symptom_timeline`, rebuilt embeddings using the same model revision and
cutoff, and reran the `symptom_notes` query. Before removal it retrieved the target
card; afterward it returned no matches. The triage service returned HTTP 200 with
the fixed insufficient-evidence response and no citations, making zero generation
calls. See [the recorded check](../evaluation/card-removal-result.json). This is one
synthetic development case, not a claim about all missing-evidence situations.

**Phase 4 automated checks passed:** API tests verify the SSE contract, early
actions, final/error exclusivity, no model text before validation, and stable request
IDs. Simulated ASGI connections verify an action is sent while generation is
blocked, disconnect cancellation on ASGI 2.0 and 2.4, failed/blocked writes, and five
concurrent requests. The real compatible SDK is exercised with mocked HTTP byte
streams, including frames split across reads, premature EOF, refusal, network
failure, timeout, and cancellation that closes only the request's response.
No artificial delay was added to the production path.

**Local curl walkthrough passed (user-reported).** The user ran the medication-list
request with `curl -N` against their locally configured server and shared four
frames for request `5543e7cb-a952-45f8-90e6-46ba637b529d`: `section`,
`status: retrieving`, `status: generating`, and exactly one terminal `final`.
Event sequence numbers were 1–4 and all payload request IDs matched. The final
answer included supplements, cited `prep_medication_list`, and resolved its FDA
title and URL. No error event appeared.

This is user-reported terminal output; the assistant execution sandbox cannot
bind a listening socket. The transcript does not include arrival timestamps or
provider/model metadata. Actual upstream disconnect behavior and hosted proxy
behavior remain manual checks. `first_action_ms` in logs measures server-side time
to preparing the first action frame, not client-visible latency or model first-token
time. No streaming latency improvement is claimed.

This is not an evaluated medical system. `uv.lock` records the
tested dependencies, including the compatible SDK; keep it with `pyproject.toml`.

## Request flow and scope

1. Inspect user descriptions in history and the current message for supported
   inability-to-urinate, breathing-distress, and collapse patterns.
2. Return a fixed immediate action for a clear covered emergency. A possible
   emergency gets urgent veterinary contact before any clarifying question.
3. Handle species scope, historical reports, and an explicitly vague first turn.
4. Call the configured provider for other cases; validate its draft before display.

The model selects `route`, `reason`, `question`, and `source_ids`. The server assigns
`next_action`, resolves source titles/URLs, and generates `request_id`. Emergency
actions established by a server rule never reach the model. Draft validation checks
citation IDs, question limits, and a small set of conflicting reassurance/treatment
phrases. Those text checks do not prove clinical safety or citation support.

These are **bounded English patterns**, not a general language or medical classifier.
Tests exercise specific negation and timing constructions; arbitrary paraphrases,
complex chronology, quoted text, mixed languages, and other emergencies remain
unvalidated. A normal report clears only its corresponding concern. An unmatched
rule is not evidence that waiting is safe. No veterinarian has reviewed this demo.
Do not use it for real treatment decisions, diagnosis, prescriptions, or dosing.

Baseline A uses two static original notes (`baseline-a-deepseek-v1`). Version B
uses retrieved cards (`rag-b-deepseek-v1`). Reference pages were checked on 2026-11-30:

- [Cornell Urgent Care](https://www.vet.cornell.edu/hospitals/services/urgent-care):
  the three covered emergency categories.
- [FDA Veterinary Medication Errors](https://www.fda.gov/animal-veterinary/product-safety-information/veterinary-medication-errors):
  what to include in a medication list for the veterinarian.

## API contract

- `species`: `cat`, `dog`, or `other`. A covered emergency takes priority over the
  scope explanation for `other`.
- `message`: trimmed text, 1–2,000 characters.
- `history`: `[]`, one previous `user` description, or that description followed by
  one `assistant` question. Each entry has `role` and `content`. Do not append a
  whole conversation; this demo supports one follow-up. Extra fields and risk
  labels are rejected. Assistant text is not treated as symptom evidence.
- Response: `route`, `next_action`, `reason`, `question`, `source_ids`, `sources`,
  and `request_id`. Successful responses use HTTP 200; malformed input uses 422;
  provider failures use 503. Chat results also include an `X-Request-ID` header.

## Code map

```text
backend/
  main.py       # Endpoints, provider lifecycle, request metadata logs
  schemas.py    # API contract and model draft schema
  triage.py     # Routing, output validation, and fallback
  rules.py      # Covered emergency patterns and history handling
  providers.py  # Stub, DeepSeek adapter, and unavailable-provider fallback
  streaming.py  # SSE framing, terminal events, disconnects, and bounded delivery
  observability.py # Shared metadata-only request logs
  prompts.py    # Versioned baseline A prompt
  sources.py    # Server-owned citations and two static factual notes
  examples.py   # /docs walkthroughs
  knowledge.py  # Validated knowledge cards and index manifest
  retrieval.py  # Local dense retrieval, filters, and artifact validation
  build_index.py          # Offline document embedding and index builder
  evaluate_retrieval.py   # Development Recall@3, with no model API call
knowledge/
  cards.jsonl   # 14 source-backed factual notes
evaluation/
  retrieval-dev.jsonl     # 16 separate synthetic development cases
  retrieval-results.jsonl # Actual card-level retrieval results
  card-removal-result.json # Real-embedding insufficient-evidence acceptance check
frontend/       # Mallow React UI (see frontend/README.md)
design/         # Approved mockup and UI screenshots
tests/
  test_chat.py      # API contract checks
  test_triage.py    # Routing and failure regressions
  test_provider.py  # DeepSeek JSON parsing and SDK transport checks
  test_provider_stream.py # Upstream SDK streaming, partial frames, and cleanup
  test_streaming.py # SSE contract, cancellation, timeouts, and concurrent requests
  test_rag.py       # Corpus, retrieval boundaries, citations, and FAISS checks
  test_retrieval_runtime.py # Cached-model build and API checks in fresh processes
  test_stub_delay.py # Stub-only streaming delay setting
```

The Phase 3 basic walkthrough and card-removal checks are complete. Phase 4 code,
offline checks, and the user-reported ordinary local curl walkthrough have passed.
Phase 5, the React UI, is implemented in `frontend/`. The next phases are matched A/B
evaluation and deployment, which have their own acceptance checks in the plan.
