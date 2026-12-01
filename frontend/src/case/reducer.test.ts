import { describe, expect, test } from 'vitest';
import { buildRequest, canSend, caseReducer, initialState, type CaseAction, type CaseState } from './reducer';
import type { StreamEvent } from '../api/types';
import { ACTIONS, CORNELL, action, error, final, status } from '../test/fixtures';

const run = (state: CaseState, ...actions: CaseAction[]) => actions.reduce(caseReducer, state);
const ev = (event: StreamEvent): CaseAction => ({ type: 'event', event });
const section = (next: string, sources = [CORNELL]) => ev({ type: 'section', data: action(next, sources) });
const stage = (s: 'retrieving' | 'generating') => ev({ type: 'status', data: status(s) });
const done = (partial: Parameters<typeof final>[0]) => ev({ type: 'final', data: final(partial) });

const QUESTION = 'What symptoms are you seeing right now?';
const ready = run(initialState, { type: 'selectSpecies', species: 'dog' }, { type: 'editDraft', text: '  My dog seems unwell.  ' });
const turnOne = run(ready, { type: 'send' });
const awaiting = run(turnOne, done({ route: 'ask_followup', question: QUESTION }));
const turnTwo = run(awaiting, { type: 'editDraft', text: 'He vomited twice.' }, { type: 'send' });

describe('caseReducer', () => {
  test('selectSpecies is allowed only in the start phase', () => {
    expect(ready.species).toBe('dog');
    expect(run(turnOne, { type: 'selectSpecies', species: 'cat' }).species).toBe('dog');
  });

  test('send trims the draft, appends a turn, clears the draft, enters streaming', () => {
    expect(turnOne.phase).toBe('streaming');
    expect(turnOne.draft).toBe('');
    expect(turnOne.turns).toEqual([
      { message: 'My dog seems unwell.', stages: [], action: null, result: null, failure: null, errorType: null },
    ]);
  });

  test('send is a no-op when canSend is false', () => {
    const noSpecies = run(initialState, { type: 'editDraft', text: 'Hi' });
    const blank = run(ready, { type: 'editDraft', text: '   ' });
    const tooLong = run(ready, { type: 'editDraft', text: 'x'.repeat(2001) });
    const complete = run(turnOne, done({}), { type: 'editDraft', text: 'more' });
    for (const state of [noSpecies, blank, tooLong, turnOne, complete]) {
      expect(canSend(state)).toBe(false);
      expect(caseReducer(state, { type: 'send' })).toBe(state);
    }
    expect(canSend(ready)).toBe(true);
  });

  test('section records the action and the "action" stage on the current turn', () => {
    const state = run(turnOne, section(ACTIONS.contact, []));
    expect(state.turns[0].action).toEqual(action(ACTIONS.contact, []));
    expect(state.turns[0].stages).toEqual(['action']);
    expect(state.emergency).toBeNull();
  });

  test('status appends retrieving then generating without duplicates', () => {
    const state = run(turnOne, section(ACTIONS.contact), stage('retrieving'), stage('retrieving'), stage('generating'));
    expect(state.turns[0].stages).toEqual(['action', 'retrieving', 'generating']);
  });

  test('final ask_followup on turn 1 → awaiting_reply', () => {
    expect(awaiting.phase).toBe('awaiting_reply');
    expect(awaiting.turns[0].result?.question).toBe(QUESTION);
  });

  test('final contact_vet on turn 1 → complete', () => {
    expect(run(turnOne, done({})).phase).toBe('complete');
  });

  test('final ask_followup on turn 2 → complete (the case still ends)', () => {
    expect(run(turnTwo, done({ route: 'ask_followup', question: 'Another?' })).phase).toBe('complete');
  });

  test('buildRequest on turn 1 sends history []', () => {
    expect(buildRequest(turnOne)).toEqual({ species: 'dog', message: 'My dog seems unwell.', history: [] });
  });

  test('buildRequest on turn 2 sends history [user turn-1 message, assistant question]', () => {
    expect(buildRequest(turnTwo)).toEqual({
      species: 'dog',
      message: 'He vomited twice.',
      history: [
        { role: 'user', content: 'My dog seems unwell.' },
        { role: 'assistant', content: QUESTION },
      ],
    });
  });

  test('an emergency section pins the emergency with instant=true until a status arrives', () => {
    const pinned = run(turnOne, section(ACTIONS.emergency));
    expect(pinned.emergency).toEqual({ action: ACTIONS.emergency, reason: null, sources: [CORNELL], instant: true });
    expect(run(pinned, stage('retrieving')).emergency?.instant).toBe(false);
  });

  test('final emergency_now pins action, reason, sources', () => {
    const state = run(turnOne, section(ACTIONS.emergency), done({
      route: 'emergency_now', next_action: ACTIONS.emergency, reason: 'You reported that your pet cannot pass urine.', sources: [CORNELL],
    }));
    expect(state.emergency).toEqual({
      action: ACTIONS.emergency, reason: 'You reported that your pet cannot pass urine.', sources: [CORNELL], instant: true,
    });
    expect(state.phase).toBe('complete');
  });

  test('a later contact section does not unpin or downgrade an emergency', () => {
    const state = run(turnOne, section(ACTIONS.emergency), section(ACTIONS.contact, []));
    expect(state.emergency?.action).toBe(ACTIONS.emergency);
  });

  test('error event stores the StreamError as result, failure "error", errorType, → complete', () => {
    const state = run(turnOne, ev({ type: 'error', data: error({ error_type: 'provider_timeout' }) }));
    expect(state.turns[0]).toMatchObject({ result: error({ error_type: 'provider_timeout' }), failure: 'error', errorType: 'provider_timeout' });
    expect(state.phase).toBe('complete');
  });

  test('ended interrupted / network sets failure and → complete', () => {
    for (const outcome of ['interrupted', 'network'] as const) {
      const state = run(turnOne, { type: 'ended', outcome });
      expect(state.turns[0].failure).toBe(outcome);
      expect(state.phase).toBe('complete');
    }
  });

  test('invalid removes the newest turn, restores its text to draft, notice "invalid", returns to start or awaiting_reply', () => {
    expect(run(turnOne, { type: 'invalid' })).toMatchObject({ phase: 'start', turns: [], draft: 'My dog seems unwell.', notice: 'invalid' });
    const second = run(turnTwo, { type: 'invalid' });
    expect(second).toMatchObject({ phase: 'awaiting_reply', draft: 'He vomited twice.', notice: 'invalid' });
    expect(second.turns).toHaveLength(1);
  });

  test('stopped on turn 1 → start, turn removed, draft restored, species still set and changeable, notice "stopped"', () => {
    const state = run(turnOne, section(ACTIONS.contact), stage('retrieving'), { type: 'stopped' });
    expect(state).toMatchObject({ phase: 'start', turns: [], draft: 'My dog seems unwell.', species: 'dog', notice: 'stopped' });
    expect(run(state, { type: 'selectSpecies', species: 'cat' }).species).toBe('cat');
  });

  test('stopped on turn 2 → awaiting_reply, turn 2 removed, reply restored, turn 1 kept', () => {
    const state = run(turnTwo, section(ACTIONS.contact), { type: 'stopped' });
    expect(state).toMatchObject({ phase: 'awaiting_reply', draft: 'He vomited twice.', notice: 'stopped' });
    expect(state.turns).toHaveLength(1);
    expect(state.turns[0].result?.question).toBe(QUESTION);
  });

  test('stopped after an emergency section → complete, emergency kept, turn kept', () => {
    const state = run(turnOne, section(ACTIONS.emergency), { type: 'stopped' });
    expect(state.phase).toBe('complete');
    expect(state.emergency?.action).toBe(ACTIONS.emergency);
    expect(state.turns).toHaveLength(1);
  });

  test('stream events are ignored outside the streaming phase', () => {
    const complete = run(turnOne, done({}));
    expect(run(complete, section(ACTIONS.emergency))).toBe(complete);
  });

  test('reset returns initialState', () => {
    expect(run(turnTwo, section(ACTIONS.emergency), { type: 'reset' })).toEqual(initialState);
  });
});
