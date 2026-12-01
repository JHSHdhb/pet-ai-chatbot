// A fetch double whose response body is a ReadableStream the test controls.
import type { ChatRequest } from '../api/types';
import { REQUEST_ID } from './fixtures';

export interface FakeRequest {
  url: string;
  init: RequestInit;
  body: ChatRequest;
  signal: AbortSignal;
  push(text: string | Uint8Array): void;
  close(): void;
  fail(): void;
}

const encoder = new TextEncoder();

export function createFakeServer(): { fetch: typeof fetch; requests: FakeRequest[] } {
  const requests: FakeRequest[] = [];

  const fakeFetch = async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const signal = init.signal ?? new AbortController().signal;
    if (signal.aborted) throw new DOMException('The operation was aborted.', 'AbortError');
    let controller!: ReadableStreamDefaultController<Uint8Array>;
    let done = false;
    const stream = new ReadableStream<Uint8Array>({
      start(c) {
        controller = c;
      },
    });
    const finish = (fn: () => void) => {
      if (done) return;
      done = true;
      fn();
    };
    signal.addEventListener('abort', () =>
      finish(() => controller.error(new DOMException('The operation was aborted.', 'AbortError'))),
    );
    requests.push({
      url: String(input),
      init,
      body: JSON.parse(String(init.body)),
      signal,
      push: (text) => {
        if (!done) controller.enqueue(typeof text === 'string' ? encoder.encode(text) : text);
      },
      close: () => finish(() => controller.close()),
      fail: () => finish(() => controller.error(new TypeError('network error'))),
    });
    return new Response(stream, {
      status: 200,
      headers: { 'Content-Type': 'text/event-stream', 'X-Request-ID': REQUEST_ID },
    });
  };

  return { fetch: fakeFetch as typeof fetch, requests };
}

export function frame(event: string, data: object, seq = 1): string {
  return `id: ${REQUEST_ID}:${seq}\nevent: ${event}\ndata: ${JSON.stringify(data)}\n\n`;
}
