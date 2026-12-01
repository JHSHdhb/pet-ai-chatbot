# Pet Medical Triage Chatbot | A backend-first portfolio project

**Start with one working API call.** In your first two hours, aim to submit a fictional cat case in FastAPI’s `/docs`, receive a clear next action, and open the source that supports it. This small milestone exercises API design, routing, and testing before you need a model API key.

**Working assumptions.** One developer with basic Python experience, building a portfolio demo for SWE, backend, or AI engineering interviews. Version 1 accepts English symptom descriptions for dogs and cats and supports one follow-up turn. Use synthetic cases for the public demo. Chinese input can be a separately tested extension. The estimated 20–34 hands-on hours include a small evaluation. Learning Python, arranging veterinary review, and resolving cloud-account issues would add time.

## 1. Research findings that shape the design

| Finding | Implementation decision |
|---|---|
| AAHA/AVMA define teletriage around the urgency of referral. Cornell lists respiratory distress, sudden collapse, and inability to urinate among emergencies. [1–3] | Lead with what the owner should do next. A clear, covered emergency gets a fixed action and source without a model call. An unmatched rule triggers further assessment or veterinary contact. It provides no basis for telling the owner that waiting is safe. |
| FDA guidance distinguishes the regular veterinarian, local emergency animal hospital, and animal poison control services. Its site policy places most material in the public domain, with exceptions. [4–6] | Seed the distributable corpus with FDA-authored material after checking page-specific exceptions. Record geographic scope. US telephone numbers need a US context. Cornell and AAHA can support factual checks; verify permission before indexing or redistributing their wording. |
| FastAPI can validate a response against a Pydantic model. DeepSeek JSON Output returns JSON; local Pydantic validation checks the schema, and the adapter handles refusals, blank content, and incomplete responses. [7–9] | Give the UI a stable contract. Separately check that the action is consistent with the evidence. A perfectly formatted answer can still contain a poor recommendation. |
| FastAPI supports SSE over POST. DeepSeek supports streamed Chat Completions; partial content still needs validation before display. [11–13] | Send an established action or a complete, source-backed section first. Validate the final result before display. Measure time to useful content separately from time to completion. |

## 2. Build order and definition of done

| Phase | Hands-on time | Work | Acceptance check |
|---|---:|---|---|
| 1 · API skeleton | 2–3 h | Create `GET /health`, `POST /api/chat`, request/response schemas, a fixed model stub, and three API tests. | Replay cases in `/docs` without a key. Health returns 200, the emergency fixture produces the expected action, and whitespace-only input returns 422. |
| 2 · Routing and LLM baseline A | 3–5 h | Add an emergency-first branch, a clarification branch, and a provider-failure fallback. Connect the compatible `AsyncOpenAI` client to DeepSeek Chat Completions with JSON Output and local schema validation. Record the model ID and baseline prompt. | A clear emergency makes zero model calls. An ordinary case completes a real API call. On a simulated provider timeout, the user still sees a next step for contacting a veterinarian. |
| 3 · Knowledge base and RAG version B | 4–6 h | Write about 10–20 source-backed cards across three topics. Embed them offline, filter by species, and retrieve up to three cards for a query. | Inspect the top three for a given question. Click a citation and verify it supports the claim. Remove the relevant card and confirm the insufficient-evidence path. |
| 4 · Streaming and async | 3–5 h | Add `POST /api/chat/stream` over the same triage service. Handle cancellation, provider timeouts, and interrupted streams. | `curl -N` receives substantive content before completion. Exercise disconnects, upstream failure, and concurrent requests. Each completed connection has exactly one terminal event. |
| 5 · React UI | 2–4 h | Add species selection, symptoms, action card, citations, follow-up, and cancel. Submit a POST with `fetch` and parse SSE frames. | Walk through an emergency and an ordinary two-turn case in the browser. Check keyboard submission, readable actions and errors, and starting fresh after reload. |
| 6 · Evaluation and optimization C | 4–7 h | Compare A/B on frozen cases. Identify one bottleneck with timings, then compare B/C under matched conditions. Save case-level measurements and failures. | Reproduce the results table from the same inputs. Explain the denominator or start/end points for relevance, emergency misses, and latency. |
| 7 · Deployment and portfolio | 2–4 h | Package with Docker and deploy to a container host that supports long-lived responses. Configure secrets on the host and give the demo synthetic cases. [16] | Replay a case at the hosted URL. Check for proxy buffering. Document a local start command, demo entry point, measurement protocol, and limitations in the README. |

For a shorter first milestone, complete phases 1–3 and use `/docs` to show how retrieval changes the answer to the same question. Streaming, deployment, and performance improvements each have separate acceptance checks.

## 3. First evening checklist

1. Create `backend/__init__.py`, `backend/main.py`, `backend/schemas.py`, and `tests/test_chat.py`. Instantiate `app = FastAPI()` in `main.py` and define the two endpoints. Use fictional fixtures. The first stub can recognize only the exact emergency phrase below; document that narrow scope in the README.
2. From the project root, create an environment and install dependencies. Built-in SSE support arrived in FastAPI 0.135.0. Lock the dependency versions you actually test after the first successful run. [11,18]

~~~bash
python -m venv .venv
source .venv/bin/activate
python -m pip install "fastapi[standard]>=0.135.0,<1" pytest httpx
python -m uvicorn backend.main:app --reload
~~~

   On Windows PowerShell, activate with `.\.venv\Scripts\Activate.ps1`. Run the server command after defining `app` in `backend/main.py`.

3. Open `http://127.0.0.1:8000/docs` or send the following requests from a second terminal. Expect `{"status":"ok"}` from the first and `route=emergency_now` from the second. For the third test, send whitespace-only symptoms and have the validator trim and reject the empty value. [18]

~~~bash
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"species":"cat","message":"My cat keeps trying to pee but no urine comes out.","history":[]}'
~~~

4. Run `python -m pytest -q`. Once the three tests pass with model network access disabled, make the first commit. Then install `openai`, set `TRIAGE_PROVIDER=deepseek`, put the key in the server environment as `DEEPSEEK_API_KEY`, and select the model with `DEEPSEEK_MODEL`, and run one ordinary case through a real model. Keep the stub for everyday tests. [8]

## 4. API contract and the two request paths

This synthetic request and expected response use the same English fixture as the Chinese edition. The model supplies source IDs only. The API adds titles and usable URLs in `sources` from its local registry; the emergency path uses the same registry. The request ID is illustrative.

~~~json
{
  "species": "cat",
  "message": "My cat keeps trying to pee but no urine comes out.",
  "history": []
}
~~~

~~~json
{
  "route": "emergency_now",
  "next_action": "Go to the nearest emergency veterinary hospital now.",
  "reason": "You reported repeated attempts to urinate with no urine passing.",
  "question": null,
  "source_ids": ["cornell_urgent_care"],
  "sources": [
    {
      "id": "cornell_urgent_care",
      "title": "Urgent Care | Cornell University Hospital for Animals",
      "url": "https://www.vet.cornell.edu/hospitals/services/urgent-care"
    }
  ],
  "request_id": "example-001"
}
~~~

**Emergency path.** On every turn, read the current symptoms alongside the case history and distinguish current, past, and negated reports. For an explicit red flag the prototype covers, return its fixed action immediately. The server resolves its source. Test “keeps trying but no urine comes out,” “urinated normally today,” and “urinated normally yesterday but cannot today.” The second phrase should clear this particular rule only; the rest of the case still matters. If a possible emergency remains ambiguous, show the action to contact an emergency veterinarian promptly before requesting further information. [2,3]

**Ordinary and insufficient-information paths.** The other `route` values are `contact_vet` and `ask_followup`. Ask one targeted question only if the answer could change the next action. If uncertainty persists on the second turn, give a veterinary-contact next step. A useful ordinary fixture is “I’m taking my dog to the vet. Should I include supplements on my medication list?” Its answer should cite FDA guidance on bringing a list of prescription drugs, over-the-counter products, and supplements. Resolve titles and URLs server-side from `source_ids`. [6]

**Contract details.** Allow `species` values `cat`, `dog`, and `other`. The last gets a scope explanation and veterinary referral; show the emergency action first if a clear red flag has already been reported. Cap `message` at, for example, 2,000 characters. `history` holds at most the preceding description and follow-up question. Treat any client-supplied previous risk label as untrusted. Validate model fields, route values, and allowed citation IDs, then check for text that conflicts with the action. A provider outage on the ordinary JSON endpoint can return 503 with a fixed veterinary-contact message and `request_id`. An open SSE connection ends with an `error` carrying the same guidance. The emergency route works independently of these providers.

## 5. Implementing retrieval-augmented generation

Retrieval-augmented generation (RAG) has two jobs here: find the cards in your collection that answer this question, then use the model to write an answer grounded in those cards.

**Build a corpus small enough to inspect.** Start with “signs that warrant emergency care,” “whom to call after a suspected ingestion,” and “what information to prepare for a veterinary call.” Put one independently checkable action or fact per record in `knowledge/cards.jsonl`. Store `id`, `species`, `topic`, `text`, `source_title`, `source_url`, `region`, `reviewed_on`, and `reuse_basis`. For FDA-authored materials, check exceptions on the specific page. Where reuse terms are unclear, retain the reference and your own factual notes. Keep evaluation cases separately in `evaluation/`. [2–6]

**Build offline, retrieve online.** Embed the card text ahead of time and save the model ID, index version, and vector-to-card-ID mapping. Encode the incoming query with the same model. Search applicable species-specific and general cards. For this small corpus, FAISS `IndexFlatIP` is sufficient. L2-normalize both document and query vectors so inner product ranks by cosine similarity. Start with `top_k=3`, inspect development errors, and tune the insufficient-evidence threshold on the development set. [10,19]

**Constrain the model’s job.** Ask it to use the retrieved evidence to explain the reported symptom, next step, or missing information. Require the agreed fields and card IDs. Treat retrieved text as reference material. A model result cannot lower an emergency decision already made. Check automatically that each cited card belongs to the allowed set. During evaluation, separately audit whether the cited card actually supports the associated claim. Keep diagnoses, prescriptions, and dosing outside the prototype. [1,7,9]

## 6. Streaming that can be demonstrated and measured

- **Events.** A `status` event may say that retrieval is under way. A `section` carries substantive content established by a server rule or reviewed card and compatible with the current action. For model-assisted sections, wait until the relevant content and source are complete and validated; otherwise wait for `final`. Return the entire validated response in `final` or send a terminal `error` on failure. The UI discards incomplete JSON and keeps any emergency action already displayed. [11–13]
- **Async and cancellation.** Await the external model and online embedding calls. Build the index offline and load it at startup. Use `AbortController` in React and close the upstream stream when the server detects a disconnect. Parse SSE frames across network reads; one read can hold a partial frame or several frames. [8,11,13]
- **Hosted acceptance.** Add a controlled delay to a synthetic ordinary case and confirm that a useful `section` arrives at the hosted URL before `final`. Remove the delay before benchmarking. If only a status indicator arrives early, record that as progress feedback. Replaying a finished answer character by character does not establish real-time model streaming.

## 7. Measuring the two résumé claims

**Freeze cases before comparing versions.** Start with 16 development cases for iterating on rules, prompts, and retrieval. Create 40 separate holdout cases for a modest portfolio evaluation. A possible mix is 10 clear emergencies, 10 source-backed veterinary-contact or visit-preparation questions, 10 cases with missing information, and 10 with negation, past history, or distractors. Store `expected_route`, `must_include`, and `gold_source_ids` with the rationale and reviewer. Split by underlying scenario. Keep paraphrases and translations on the same side. Count emergency cases from their labels; report the denominator even for zero misses. Without veterinary review, describe the result as performance on synthetic cases scored against a project rubric. [14]

| Question | Experiment or metric |
|---|---|
| Did answer relevance improve? | **Compare A with B.** A uses the same safety rules, model, and output contract. B adds retrieval and the domain prompt. Shuffle the order of paired answers and hide version names. Score against required points: 0 for unrelated or contradictory, 1 for partial coverage, 2 for complete coverage. Relevance = total score ÷ (2 × number of cases). Score a missing or invalid answer as 0. Also report the same pre-labelled model-eligible subset for both versions. A/B estimates the combined effect of retrieval and prompting. |
| Did retrieval miss the evidence, or did generation misuse it? | For cases pre-labelled as retrieval-eligible with gold evidence, compute per-case `Recall@3` as gold IDs in the top three divided by all gold IDs, then average across cases. An eligible query with zero results scores 0. Separately report supported claims divided by audited claims. Inspect at least one case where retrieval found a relevant card and the answer omitted a required point, if observed. |
| Did it miss emergencies or escalate everything? | Emergency miss rate = expected emergencies without timely user-visible emergency action ÷ expected emergencies. False escalation rate = non-emergencies routed to immediate emergency care ÷ non-emergencies. Count a timeout with no action as a miss on an emergency. Repair failing critical regression cases. Once a holdout case informs a fix, retire it to the regression set and retest on fresh holdout cases. |
| Did total request time improve? | **Compare B with C.** Change one measured bottleneck, such as reusing an upstream client or moving a repeatedly loaded index to startup only if B genuinely reloads it. Match model, prompt, index contents, output cap, region, and case mix. Record actual output length, cache state, retries, and failure rate. Recheck C’s answer quality. [15,17] |

**Time the user experience.** Start at client request dispatch. Stop one timer at the first visible, validated, substantive content, and another after the complete `final` event has arrived and passed validation. Time model-first-token latency separately. Warm up, then interleave B and C at concurrency 1 and 5 for three rounds. Report p50, p95, success counts, and timeouts for each condition. Split emergency shortcuts from ordinary model calls. A fixed subset of 10 representative performance cases can control API spend; flag uncertainty in tail estimates from small samples. [15,17]

**Report the actual arithmetic.** Relative relevance gain = `(B−A)/A × 100%`. Relative p50 end-to-end latency reduction = `(B−C)/B × 100%`. For example, a score moving from 0.60 to 0.72 gains 12 percentage points, which is a 20% relative increase. This is illustrative. For a zero baseline, report raw values and the absolute difference. The 27% and 30% in the draft résumé remain unverified. A negative result can still document a bottleneck, failure pattern, or trade-off. Use the dates when the project actually took place.

## 8. Final demo and deliverables

Show three things: (1) disconnect the model and demonstrate that an emergency still receives an immediate action, (2) compare A/B on one ordinary case and open the retrieved cards and the citation actually used, and (3) run a follow-up and cancellation on the hosted UI, then explain p50, p95, and one failure from the results table. Keep `backend/`, `frontend/`, `knowledge/`, `evaluation/`, `tests/`, `Dockerfile`, `.env.example`, and `README.md` in the repository. Save case-level results in `evaluation/results.jsonl` with version, timing, usage, and scores. Default logs should retain request ID, route, duration, and error type. Request limits and output caps help keep demo costs predictable.

## Primary sources

References correspond to the numbers in the text. Lock software to the versions actually tested and record the review date on each knowledge card. Research checked on 2026-11-30.

1. AAHA / AVMA. [Telehealth definitions](https://www.aaha.org/wp-content/uploads/globalassets/02-guidelines/telehealth/telehealthgl_definitionspdf.pdf)
2. Cornell University Hospital for Animals. [Urgent Care](https://www.vet.cornell.edu/hospitals/services/urgent-care)
3. Cornell Feline Health Center. [Feline Lower Urinary Tract Disease](https://www.vet.cornell.edu/departments-centers-and-institutes/cornell-feline-health-center/health-information/feline-health-topics/feline-lower-urinary-tract-disease)
4. U.S. FDA. [Who Do You Call if You Have a Pet Emergency?](https://www.fda.gov/animal-veterinary/animal-health-literacy/who-do-you-call-if-you-have-pet-emergency)
5. U.S. FDA. [Website Policies, including reuse conditions](https://www.fda.gov/about-fda/about-website/website-policies)
6. U.S. FDA. [Veterinary Medication Errors](https://www.fda.gov/animal-veterinary/product-safety-information/veterinary-medication-errors)
7. FastAPI. [Response Model](https://fastapi.tiangolo.com/tutorial/response-model/)
8. DeepSeek. [Your First API Call, including compatible SDK usage](https://api-docs.deepseek.com/)
9. DeepSeek. [JSON Output](https://api-docs.deepseek.com/guides/json_mode)
10. Faiss. [MetricType and distances](https://github.com/facebookresearch/faiss/wiki/MetricType-and-distances)
11. FastAPI. [Server-Sent Events](https://fastapi.tiangolo.com/tutorial/server-sent-events/)
12. DeepSeek. [Chat Completions, including streaming and termination reasons](https://api-docs.deepseek.com/api/create-chat-completion/)
13. MDN. [Using the Fetch API](https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API/Using_Fetch)
14. OpenAI. [Evaluation best practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices)
15. NVIDIA. [AIPerf metrics reference](https://docs.nvidia.com/aiperf/reference/ai-perf-metrics-reference)
16. FastAPI. [FastAPI in Containers — Docker](https://fastapi.tiangolo.com/deployment/docker/)
17. OpenAI. [Latency optimization](https://developers.openai.com/api/docs/guides/latency-optimization)
18. FastAPI. [First Steps](https://fastapi.tiangolo.com/tutorial/first-steps/)
19. OpenAI. [Embeddings](https://developers.openai.com/api/docs/guides/embeddings)
