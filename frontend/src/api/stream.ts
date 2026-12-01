// POST /api/chat/stream and deliver validated SSE events. Success requires a
// terminal `final`; nothing here retries or infers an answer.
import { createSseParser, type SseFrame } from './sse';
import type { ChatRequest, StreamEvent } from './types';

export type StreamOutcome = 'final' | 'error' | 'interrupted' | 'network' | 'invalid' | 'aborted';

const EVENT_TYPES = new Set(['section', 'status', 'final', 'error']);

function toEvent(frame: SseFrame): StreamEvent | null {
  if (!EVENT_TYPES.has(frame.event)) return null;
  try {
    return { type: frame.event, data: JSON.parse(frame.data) } as StreamEvent;
  } catch {
    return null;
  }
}

function isAbort(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError';
}

export async function streamChat(
  request: ChatRequest,
  opts: { signal: AbortSignal; onEvent: (event: StreamEvent) => void; fetchImpl?: typeof fetch },
): Promise<StreamOutcome> {
  const { signal, onEvent, fetchImpl = fetch } = opts;
  if (signal.aborted) return 'aborted';

  let response: Response;
  try {
    response = await fetchImpl('/api/chat/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify(request),
      signal,
    });
  } catch (error) {
    return isAbort(error) || signal.aborted ? 'aborted' : 'network';
  }
  if (response.status === 422) return 'invalid';
  if (!response.ok || !response.body) return 'network';

  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8');
  const parser = createSseParser();
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return 'interrupted';
      for (const frame of parser.push(decoder.decode(value, { stream: true }))) {
        const event = toEvent(frame);
        if (!event) continue;
        onEvent(event);
        if (event.type === 'final' || event.type === 'error') {
          reader.cancel().catch(() => {});
          return event.type;
        }
      }
    }
  } catch (error) {
    return isAbort(error) || signal.aborted ? 'aborted' : 'interrupted';
  }
}
