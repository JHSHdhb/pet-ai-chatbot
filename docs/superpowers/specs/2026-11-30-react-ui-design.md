# Mallow: React chat UI for the pet triage API (Phase 5)

Approved visual reference: `design/mallow-demo.png` (source `design/mockup.html`).
The user approved this look on 2026-11-30 ("I love it").

## Intent

Phase 5 of [the project plan](../../../Pet-Triage-Plan-EN.md): a browser UI for the
existing FastAPI triage backend. It is a portfolio demo for SWE / AI-engineering
interviews, so it has to (a) feel polished and distinctive, and (b) visibly show the
backend's real behavior: emergency-first rules, one follow-up, cited sources, SSE
streaming, and cancellation.

The user asked for a creative chatbot interface in a macaron palette with pet
imagery, following UI/UX principles.

## Goals

- Walk through an emergency case and an ordinary two-turn case in the browser
  (plan's Phase 5 acceptance check).
- Species selection, symptom input, next-step card, citations, one follow-up, cancel.
- POST with `fetch` to `/api/chat/stream` and parse SSE frames across network reads.
- Keyboard submission (Enter sends, Shift+Enter newline), readable actions and errors.
- Reloading the page starts fresh (no persisted conversation).
- Match the approved mockup: tokens, type, layout, mascot, illustrations.
- Responsive from 360px phones to desktop.

## Non-goals

- No backend changes beyond the stub-only demo delay below (the API contract is fixed).
- No accounts, persistence, history list, dark mode, i18n, or deployment (Phase 7).
- No calls to `/api/chat` or `/api/chat/rag`; streaming is the only path.
- No real pet photos; all imagery is inline SVG drawn for this project.

## Anti-goals (failure even if it "works")

- Cuteness obscuring urgency: an emergency must never look calm or be scrolled away.
- Raw or partial model text shown to the user (the server never sends it; the UI must
  not fake token-by-token typing either).
- Implying more conversation than the API supports (a free-form endless chat).
- Auto-retrying a failed or interrupted request, or inferring success without a
  terminal `final` event (README: "Do not automatically retry or infer a successful answer").

## Constraints: the API as it exists

`POST /api/chat/stream`, body `{species, message, history}`:

- `species`: `"cat" | "dog" | "other"`.
- `message`: trimmed, 1–2,000 chars. Whitespace-only → HTTP 422 JSON before any stream.
- `history`: `[]` on turn 1; on turn 2 exactly
  `[{role:"user", content:<turn-1 message>}, {role:"assistant", content:<the question>}]`.
  More than one follow-up is impossible (max length 2, fixed order).
- Response: `text/event-stream`, `X-Request-ID` header. Frames are
  `id: <request_id>:<seq>\nevent: <name>\ndata: <json>\n\n`. Comment-only keep-alive
  frames (`: keep-alive\n\n`) arrive every 5 s while idle.

Events:

| Event | Payload | UI meaning |
| --- | --- | --- |
| `section` | `request_id, next_action, source_ids, sources` | An established next step. Show immediately. May arrive twice; a later one replaces the action (e.g. upgrade to emergency). |
| `status` | `request_id, stage: "retrieving" \| "generating"` | Progress only. |
| `final` | `ChatResponse`: `route, next_action, reason, question, source_ids, sources, request_id` | Terminal success. |
| `error` | `ChatResponse` + `error_type` | Terminal failure that still carries contact guidance in `next_action`/`reason`. |

Server constants the UI maps to tones (exact strings, from `backend/triage.py`):

- `"Go to the nearest emergency veterinary hospital now."` → **emergency** (raspberry)
- `"Contact an emergency veterinarian now for guidance."` → **urgent** (apricot)
- `"Contact a veterinarian for guidance on the next step."` → **contact** (blueberry)
- Any other string → **contact** (blueberry). `route === "emergency_now"` always → emergency.

Routing facts that shape the UI:

- Clear emergencies: `section` (emergency action) then `final` with no `status` events.
- Possible emergency on turn 1: `final` with `route: ask_followup`, urgent action, and a
  question. On turn 2 the same rule gives `contact_vet` (never a second question).
- Vague first turn: `ask_followup` with a general question.
- `species: "other"`: emergency rules still apply first; otherwise a fixed
  "This demo supports cats and dogs only." `contact_vet` answer.
- Ordinary cases: `section` (contact action) → `status: retrieving` → `status: generating`
  → `final` (or `error`). Insufficient evidence is a `final` with no sources.
- Errors after headers (provider timeout, missing index, etc.) arrive as an `error` event.
  EOF without a terminal event means interrupted.

The backend has no CORS middleware. In development, Vite proxies `/api` and `/health`
to `http://127.0.0.1:8000`. This keeps the backend unchanged.

## Stub demo delay (user's decision, 2026-11-30)

With the offline stub, an ordinary stream finishes in well under a second, so the paw
trail flashes by and Stop can't be pressed. The user chose a stub-only delay setting:

- `STUB_STREAM_DELAY_SECONDS` env var, read in `create_provider()` when
  `TRIAGE_PROVIDER=stub`; default `0` (current behavior unchanged).
- `StubProvider.generate_stream` awaits `asyncio.sleep(delay)` before returning; the
  non-streaming `generate` (used by `/api/chat` and `/api/chat/rag`) is unaffected.
  The sleep is cancellable, so a client disconnect still cancels the request.
- Accepts a number from 0 to 10 (below the 20 s generation deadline). Anything else
  fails at startup with a clear message.
- DeepSeek and the production path are untouched. Tests cover: default 0, the delay is
  applied to streaming only, cancellation during the delay, and rejected values.
- README documents it next to the Phase 5 run instructions, e.g.
  `STUB_STREAM_DELAY_SECONDS=2 uv run uvicorn backend.main:app --reload`.
- This also serves the plan's Phase 7 "controlled delay" hosted check.

## Approaches considered

1. **Vite + React + TypeScript SPA in `frontend/`, plain CSS with custom-property tokens,
   a hand-written SSE parser over `fetch` + `ReadableStream`, `useReducer` state.**
   *Chosen.* Matches the plan's `frontend/` folder, needs no backend change, tokens come
   straight from the mockup, and the parser (about 60 lines) is small and unit-testable
   for split frames and keep-alives.
2. **Next.js.** Rejected: SSR and routing go unused, and it adds a second server beside
   FastAPI for a single-screen app.
3. **`EventSource` or `@microsoft/fetch-event-source`.** `EventSource` cannot POST a body,
   so it's ruled out. The library works but retries by default, which conflicts with the
   no-auto-retry rule; owning the parser is also a better interview talking point.
4. **Tailwind.** Workable, but the mockup's token set maps 1:1 onto CSS variables and the
   component count is small; plain CSS keeps the markup readable.

The user handed over the "how" (they asked for React and talked about outcomes); these
are the assistant's calls.

## Conversation model (state machine)

One "case" = up to two user turns. State lives in a single reducer.

```
idle ──send──▶ streaming(turn 1) ──final: ask_followup──▶ awaiting_reply
                    │                                        │ send
                    │                                        ▼
                    │                               streaming(turn 2)
                    │                                        │
                    ├─final: contact_vet / emergency_now ────┼──▶ complete
                    ├─error event / EOF / network fail ──────┴──▶ failed (case ends, guidance shown)
                    └─Stop ──▶ stopped (see below)
```

- **complete / failed:** the composer is replaced by the "This check-in is complete"
  bar with **Start a new case**. Same for a turn-2 `ask_followup`, should one ever
  arrive (show the question, but the case still ends; history can't grow).
- **Stop:** aborts via `AbortController`. A short note says Mallow stopped before
  finishing and nothing was answered (exact wording is the builder's call).
  - Turn 1 stopped → back to the **start screen** with species and text restored.
    Species is changeable again, since nothing was answered. The provisional contact
    action from the `section` is discarded; resending is a fresh turn 1.
  - Turn 2 stopped → back to `awaiting_reply` with the reply text restored in the
    composer; the turn-1 question and its action stay in the thread.
  - Exception (assistant's call): if an emergency action arrived before Stop, it stays
    pinned and the case moves to `complete`. An emergency never disappears.
  - No minimum on-screen time for progress steps (assistant's call): the paw trail
    shows only events that actually arrived. Padding the timing would be the faking the
    anti-goals forbid.
- **Emergency pinning:** once any emergency action has been shown in a case, the
  raspberry emergency card is pinned at the top of the thread (sticky) until the user
  starts a new case. Later events cannot downgrade it.
- **Start a new case:** resets everything including species. Also available any time
  from the header ("New case"); if a stream is running it is aborted first.
- **Species:** chosen on the start screen; locked for the case (sidebar says "To switch
  pets, start a new case"). "Another animal" sends `species: "other"`.

## Screens and components

Matches `design/mockup.html`. Component names are suggestions.

- **Start screen** (empty case): greeting, "Who are we checking on?", two big
  macaron species cards (cat, dog; SVGs from the mockup) as a radio group, plus a smaller
  "Different animal?" option selecting `other` with the note that Mallow covers cats and
  dogs. Description textarea with an example placeholder, three prompt chips that fill
  the textarea (not auto-send), **Start check-in** button, keyboard hint, safety note.
  Send is disabled until species and non-blank text are present; on desktop the start
  content sits in the main column next to the sidebar.
- **Sidebar** (desktop ≥ 1024px): brand, "Checking on" pet chip, the three-step "How a
  check-in works" list reflecting progress (step 2 shows "Skipped" when no question was
  needed), the emergency safety note, demo disclaimer. On narrower screens it collapses;
  the header keeps the brand and New case, and the safety note sits under the composer
  on the start screen as in the phone mockup.
- **Thread:** user bubbles (strawberry), Mallow question card (lavender, with the
  "Meanwhile" action strip toned by the action), progress row, answer card.
- **Progress (paw trail):** while streaming, three steps: "Next step ready" (a `section`
  arrived), "Reading vet notes" (`retrieving`), "Writing your answer" (`generating`),
  plus **Stop**. Steps not reached stay hollow; emergency rule answers skip straight to
  the card. After `final` it collapses to the pistachio pill ("Read N vet notes and
  checked the answer", N = sources count; if none, "Checked the answer").
- **Answer card:** header in the action tone with "Your next step" and `next_action` in
  Baloo 2; body has `reason`, numbered lemon source chips (title + publisher, opening
  `url` in a new tab, `rel="noopener noreferrer"`), and **Copy notes for your vet**.
- **Copy notes for your vet:** copies plain text: species, the user's messages, Mallow's
  question if any, next step, reason, and source titles + URLs. Shows "Copied" feedback.
  Frontend only.
- **Emergency card** (raspberry): "Emergency" label, action headline, reason (from
  `final` when available), **Find emergency vets nearby** (opens
  `https://www.google.com/maps/search/emergency+vet+near+me` in a new tab; no location
  is collected), source link. Copy under it: answered from the emergency checklist,
  shown only when no `status` event was seen.
- **Error / interrupted:** an `error` event renders the answer card in its action tone
  with the server's `reason`, plus a muted line explaining what failed in plain words
  (e.g. timeout → "Mallow couldn't finish in time"). EOF without terminal, or a network
  failure before any event, shows a fixed contact-a-vet card: "Contact a veterinarian
  for guidance on the next step." with "The connection dropped before Mallow finished."
  HTTP 422 shows the validation message near the composer and keeps the text.
- **Mascot:** the macaron-cat SVG as avatar and brand mark. It is never shown inside the
  emergency card.

## Visual system (from the mockup)

Tokens (CSS custom properties):

| Token | Hex | Role |
| --- | --- | --- |
| meringue | `#FCFAFF` | app background |
| paper | `#FFFFFF` | cards |
| ink / ink-2 / ink-3 | `#33294A` / `#6B6283` / `#9A92AE` | text (ink-3 only for non-essential hints, ≥ 14px) |
| line | `#E8E2F1` | borders |
| strawberry / ink | `#F7C5D2` / `#9C2F55` | user, pet |
| lavender / ink | `#DDD3F5` / `#5A45A3` | Mallow's question |
| pistachio / ink | `#D3EBC8` / `#2F6B3A` | progress |
| lemon / ink | `#FBEDB0` / `#765700` | sources |
| blueberry / ink | `#C9E5F4` / `#1F5D7C` | contact a vet |
| apricot / ink | `#FFD8BE` / `#9A4515` | urgent contact |
| raspberry | `#C8325F` | emergency only (white text, 5.1:1) |

Type: Baloo 2 (600–800) for headings, actions, and the brand; Lexend (300–600) for all
body text. Load via `@fontsource` packages so dev works offline.

Principles: color encodes urgency and nothing else is saturated; the only loud element is
the emergency card; whimsy lives in the start screen, mascot, and paw trail, never in
safety copy; sentence case everywhere; buttons say exactly what they do.

## Accessibility

- Species cards are a real radio group; all controls keyboard reachable with a visible
  focus ring (ink, 3px offset).
- The thread is an `aria-live="polite"` log; the emergency card is announced
  assertively (`role="alert"`) when it first appears.
- Text contrast ≥ 4.5:1 on the pastel fills (use the `*-ink` colors on tints).
- `prefers-reduced-motion`: no paw pulse or entrance animation.
- Focus moves to the composer after Stop and to the answer card heading after `final`.

## Testing and verification

- Vitest + Testing Library.
- SSE parser: frames split across chunks, multiple frames per chunk, CRLF, keep-alive
  comments, unknown events ignored, EOF without terminal reported.
- Reducer: every transition above, including section upgrade to emergency, no
  downgrade, Stop on turns 1 and 2, turn-2 `ask_followup` ending the case, history built
  exactly as the API requires.
- Component tests for the start screen (send disabled rules, Enter/Shift+Enter) and the
  answer card (sources, copy text).
- Manual end-to-end against the local backend (stub provider with
  `STUB_STREAM_DELAY_SECONDS=2`, built index): emergency case, vague two-turn case,
  ordinary medication-list case, Stop during generation, reload starts fresh. Screenshot desktop and 390px mobile
  and compare with `design/mallow-demo.png`.
- README gets a Phase 5 section: how to run the UI (`npm install`, `npm run dev`) and
  what to try.

## Settled details (assistant's calls)

- Source titles all follow `"Title | Publisher"`; chips split on `" | "` (bold title,
  plain publisher). Sources sharing a URL collapse into one chip.
- The header title of a case is the first user message, truncated to one line.
- For emergencies, the pinned raspberry card replaces the blue answer card.
- Non-422 HTTP errors before the stream opens are treated like a network failure.

## Left to the builder

File layout inside `frontend/`, component boundaries, exact animation timings, test file
names, exact copy for error lines (within the rules above), how the sidebar collapses on
tablet widths, and whether the start-screen chips are the three in the mockup or similar.
