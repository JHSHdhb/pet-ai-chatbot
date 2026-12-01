# Mallow web UI

A React chat front end for the pet triage API. It streams answers from
`POST /api/chat/stream`, keeps any emergency action pinned, cites its sources, and
supports one follow-up question per case. Built with Vite, React, and TypeScript.

![Mallow desktop answer](../design/screens/desktop-answer.png)

## Run it

You need Node 20.19+ or 22.12+ to run the UI (Vite's requirement) and the backend from
the project root. The test tools ask for Node 22.22+ or 24; this project was built
and tested on Node 24.11.

1. Start the backend. The offline stub needs no API key; the delay makes progress
   and Stop visible (0 to 10 seconds, default 0, affects stub streaming only):

   ```bash
   STUB_STREAM_DELAY_SECONDS=2 uv run uvicorn backend.main:app --reload
   ```

   To use DeepSeek instead: `uv run --env-file .env uvicorn backend.main:app --reload`.
   Streaming needs the retrieval index (`uv run python -m backend.build_index`).

2. Start the UI:

   ```bash
   cd frontend
   npm install
   npm run dev
   ```

   Open <http://localhost:5173>. Vite forwards `/api` and `/health` to
   `http://127.0.0.1:8000`. If the backend runs elsewhere, set
   `MALLOW_API=http://127.0.0.1:8001 npm run dev`.

## Things to try

| Try | What you should see |
| --- | --- |
| Cat: "My cat cannot urinate." | Red emergency card pinned at the top, answered from the rule checklist with no AI call |
| Dog: "My dog seems unwell.", then answer the question | One question card, then a next-step card; the case ends after the reply |
| Dog: "I'm taking my dog to the vet. Should I include supplements on my medication list?" | Paw-print progress, then an answer citing FDA guidance |
| Press **Stop** during "Writing your answer" | Back to the start screen with your text and pet restored |
| Reload the page | A fresh start; nothing is saved |

## Develop

```bash
npm test          # Vitest + Testing Library
npm run typecheck
npm run build     # type-checks, then writes dist/
```

```text
src/
  api/        # API types, SSE parser, streamChat client
  case/       # Case state machine, urgency tones, vet notes, useCase hook
  components/ # Start screen, thread cards, paw trail, sidebar, header, composer
  styles/     # Macaron color tokens and base styles
  test/       # Fake streaming server and payload fixtures
```

The design spec is in `docs/superpowers/specs/2026-11-30-react-ui-design.md` and the
approved mockup in `design/mallow-demo.png`.
