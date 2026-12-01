import { describe, expect, test, vi } from 'vitest';
import { streamChat } from './stream';
import type { ChatRequest, StreamEvent } from './types';
import { createFakeServer, frame } from '../test/fakeServer';
import { ACTIONS, CORNELL, action, error, final, status } from '../test/fixtures';

const REQUEST: ChatRequest = { species: 'dog', message: 'My dog seems unwell.', history: [] };

function start(fetchImpl: typeof fetch, controller = new AbortController()) {
  const events: StreamEvent[] = [];
  const outcome = streamChat(REQUEST, {
    signal: controller.signal,
    onEvent: (event) => events.push(event),
    fetchImpl,
  });
  return { events, outcome, controller };
}

describe('streamChat', () => {
  test('POSTs JSON to /api/chat/stream with Accept: text/event-stream', async () => {
    const server = createFakeServer();
    const { outcome } = start(server.fetch);
    const [request] = server.requests;
    expect(request.url).toBe('/api/chat/stream');
    expect(request.init.method).toBe('POST');
    expect(request.init.headers).toMatchObject({
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
    });
    expect(request.body).toEqual(REQUEST);
    request.close();
    await outcome;
  });

  test('delivers section, status, final in order and resolves "final"', async () => {
    const server = createFakeServer();
    const { events, outcome } = start(server.fetch);
    const request = server.requests[0];
    request.push(frame('section', action(ACTIONS.contact), 1));
    request.push(frame('status', status('retrieving'), 2));
    request.push(frame('status', status('generating'), 3));
    request.push(frame('final', final({ sources: [CORNELL] }), 4));
    await expect(outcome).resolves.toBe('final');
    expect(events.map((e) => e.type)).toEqual(['section', 'status', 'status', 'final']);
    expect(events[3]).toEqual({ type: 'final', data: final({ sources: [CORNELL] }) });
  });

  test('resolves "error" after an error event and delivers its payload', async () => {
    const server = createFakeServer();
    const { events, outcome } = start(server.fetch);
    server.requests[0].push(frame('error', error({ error_type: 'provider_timeout' })));
    await expect(outcome).resolves.toBe('error');
    expect(events).toEqual([{ type: 'error', data: error({ error_type: 'provider_timeout' }) }]);
  });

  test('resolves "interrupted" when the body ends without a terminal event', async () => {
    const server = createFakeServer();
    const { events, outcome } = start(server.fetch);
    server.requests[0].push(frame('section', action(ACTIONS.contact)));
    server.requests[0].close();
    await expect(outcome).resolves.toBe('interrupted');
    expect(events).toHaveLength(1);
  });

  test('resolves "interrupted" when the connection fails mid-stream', async () => {
    const server = createFakeServer();
    const { outcome } = start(server.fetch);
    server.requests[0].push(frame('status', status('retrieving')));
    server.requests[0].fail();
    await expect(outcome).resolves.toBe('interrupted');
  });

  test('resolves "network" when fetch rejects', async () => {
    const failing = vi.fn(() => Promise.reject(new TypeError('Failed to fetch'))) as unknown as typeof fetch;
    await expect(start(failing).outcome).resolves.toBe('network');
  });

  test('resolves "network" for a non-OK status other than 422', async () => {
    const serverError = (async () => new Response('oops', { status: 500 })) as typeof fetch;
    await expect(start(serverError).outcome).resolves.toBe('network');
  });

  test('resolves "invalid" for 422 without reading a stream', async () => {
    const invalid = (async () =>
      new Response(JSON.stringify({ detail: [{ msg: 'too long' }] }), {
        status: 422,
        headers: { 'Content-Type': 'application/json' },
      })) as typeof fetch;
    const { events, outcome } = start(invalid);
    await expect(outcome).resolves.toBe('invalid');
    expect(events).toEqual([]);
  });

  test('resolves "aborted" when the signal aborts mid-stream', async () => {
    const server = createFakeServer();
    const { outcome, controller } = start(server.fetch);
    server.requests[0].push(frame('section', action(ACTIONS.contact)));
    await Promise.resolve();
    controller.abort();
    await expect(outcome).resolves.toBe('aborted');
  });

  test('resolves "aborted" when the signal is already aborted', async () => {
    const server = createFakeServer();
    const controller = new AbortController();
    controller.abort();
    await expect(start(server.fetch, controller).outcome).resolves.toBe('aborted');
  });

  test('decodes a multi-byte character split across chunks', async () => {
    const server = createFakeServer();
    const { events, outcome } = start(server.fetch);
    const bytes = new TextEncoder().encode(frame('final', final({ reason: 'Café visit' })));
    const cut = bytes.indexOf(0xc3) + 1; // inside the two-byte "é"
    server.requests[0].push(bytes.slice(0, cut));
    server.requests[0].push(bytes.slice(cut));
    await expect(outcome).resolves.toBe('final');
    expect(events[0].type === 'final' && events[0].data.reason).toBe('Café visit');
  });

  test('ignores unknown events and frames with malformed JSON', async () => {
    const server = createFakeServer();
    const { events, outcome } = start(server.fetch);
    server.requests[0].push('event: ping\ndata: {}\n\n');
    server.requests[0].push('event: section\ndata: {not json\n\n');
    server.requests[0].push(frame('final', final()));
    await expect(outcome).resolves.toBe('final');
    expect(events.map((e) => e.type)).toEqual(['final']);
  });

  test('stops reading after the terminal event', async () => {
    const server = createFakeServer();
    const { events, outcome } = start(server.fetch);
    server.requests[0].push(frame('final', final(), 1) + frame('section', action(ACTIONS.emergency), 2));
    await expect(outcome).resolves.toBe('final');
    expect(events.map((e) => e.type)).toEqual(['final']);
  });
});
