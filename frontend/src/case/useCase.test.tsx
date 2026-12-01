import { act, renderHook, waitFor } from '@testing-library/react';
import { describe, expect, test } from 'vitest';
import { useCase } from './useCase';
import { initialState } from './reducer';
import { createFakeServer, frame } from '../test/fakeServer';
import { ACTIONS, action, final, status } from '../test/fixtures';

function setup(fetchImpl?: typeof fetch) {
  const server = createFakeServer();
  const hook = renderHook(() => useCase(fetchImpl ?? server.fetch));
  const begin = (text = 'My dog seems unwell.') => {
    act(() => {
      hook.result.current.selectSpecies('dog');
      hook.result.current.editDraft(text);
    });
    act(() => hook.result.current.send());
  };
  return { server, hook, begin };
}

describe('useCase', () => {
  test('send starts one request with the built body and streams events into state', async () => {
    const { server, hook, begin } = setup();
    begin();
    expect(server.requests).toHaveLength(1);
    expect(server.requests[0].body).toEqual({ species: 'dog', message: 'My dog seems unwell.', history: [] });
    act(() => {
      server.requests[0].push(frame('section', action(ACTIONS.contact), 1));
      server.requests[0].push(frame('status', status('retrieving'), 2));
    });
    await waitFor(() => expect(hook.result.current.state.turns[0].stages).toEqual(['action', 'retrieving']));
    act(() => server.requests[0].push(frame('final', final(), 3)));
    await waitFor(() => expect(hook.result.current.state.phase).toBe('complete'));
  });

  test('a second send while streaming starts no second request', () => {
    const { server, hook, begin } = setup();
    begin();
    act(() => {
      hook.result.current.editDraft('again');
      hook.result.current.send();
      hook.result.current.send();
    });
    expect(server.requests).toHaveLength(1);
  });

  test('two sends in the same tick start one request', () => {
    const { server, hook } = setup();
    act(() => {
      hook.result.current.selectSpecies('cat');
      hook.result.current.editDraft('My cat is sneezing.');
    });
    act(() => {
      hook.result.current.send();
      hook.result.current.send();
    });
    expect(server.requests).toHaveLength(1);
  });

  test('stop aborts the request and dispatches stopped', async () => {
    const { server, hook, begin } = setup();
    begin();
    act(() => hook.result.current.stop());
    expect(server.requests[0].signal.aborted).toBe(true);
    await waitFor(() =>
      expect(hook.result.current.state).toMatchObject({ phase: 'start', notice: 'stopped', draft: 'My dog seems unwell.' }),
    );
  });

  test('reset during a stream aborts it and ignores its late events', async () => {
    const { server, hook, begin } = setup();
    begin();
    act(() => hook.result.current.reset());
    expect(server.requests[0].signal.aborted).toBe(true);
    act(() => server.requests[0].push(frame('final', final())));
    await new Promise((resolve) => setTimeout(resolve, 10));
    expect(hook.result.current.state).toEqual(initialState);
  });

  test('a case started right after reset ignores the old request outcome', async () => {
    const { server, hook, begin } = setup();
    begin('first');
    act(() => {
      hook.result.current.reset();
      hook.result.current.selectSpecies('cat');
      hook.result.current.editDraft('second');
      hook.result.current.send();
    });
    await new Promise((resolve) => setTimeout(resolve, 10));
    expect(server.requests).toHaveLength(2);
    expect(hook.result.current.state.phase).toBe('streaming');
    expect(hook.result.current.state.turns.map((t) => t.message)).toEqual(['second']);
    expect(hook.result.current.state.notice).toBeNull();
  });

  test('interrupted outcome dispatches ended', async () => {
    const { server, hook, begin } = setup();
    begin();
    act(() => server.requests[0].close());
    await waitFor(() => expect(hook.result.current.state.turns[0].failure).toBe('interrupted'));
    expect(hook.result.current.state.phase).toBe('complete');
  });

  test('422 dispatches invalid', async () => {
    const invalid = (async () => new Response('{}', { status: 422 })) as typeof fetch;
    const { hook, begin } = setup(invalid);
    begin();
    await waitFor(() => expect(hook.result.current.state.notice).toBe('invalid'));
    expect(hook.result.current.state.draft).toBe('My dog seems unwell.');
  });

  test('unmount aborts the active request', () => {
    const { server, hook, begin } = setup();
    begin();
    hook.unmount();
    expect(server.requests[0].signal.aborted).toBe(true);
  });
});
