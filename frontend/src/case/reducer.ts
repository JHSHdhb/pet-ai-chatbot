// One case = up to two user turns (the API allows a single follow-up).
// Pure state machine; streaming side effects live in useCase.
import type { ChatRequest, ChatResponse, Source, Species, StreamAction, StreamEvent } from '../api/types';
import { toneFor } from './tones';

export const MAX_MESSAGE_LENGTH = 2000;

export type Stage = 'action' | 'retrieving' | 'generating';
export type Failure = 'error' | 'interrupted' | 'network';

export interface Turn {
  message: string;
  stages: Stage[];
  action: StreamAction | null;
  result: ChatResponse | null;
  failure: Failure | null;
  errorType: string | null;
}

export interface PinnedEmergency {
  action: string;
  reason: string | null;
  sources: Source[];
  instant: boolean;
}

export type Phase = 'start' | 'streaming' | 'awaiting_reply' | 'complete';
export type Notice = 'stopped' | 'invalid' | null;

export interface CaseState {
  phase: Phase;
  species: Species | null;
  draft: string;
  turns: Turn[];
  emergency: PinnedEmergency | null;
  notice: Notice;
}

export type CaseAction =
  | { type: 'selectSpecies'; species: Species }
  | { type: 'editDraft'; text: string }
  | { type: 'send' }
  | { type: 'event'; event: StreamEvent }
  | { type: 'ended'; outcome: 'interrupted' | 'network' }
  | { type: 'invalid' }
  | { type: 'stopped' }
  | { type: 'reset' };

export const initialState: CaseState = {
  phase: 'start',
  species: null,
  draft: '',
  turns: [],
  emergency: null,
  notice: null,
};

export function canSend(state: CaseState): boolean {
  const text = state.draft.trim();
  return (
    (state.phase === 'start' || state.phase === 'awaiting_reply') &&
    state.species !== null &&
    text.length > 0 &&
    text.length <= MAX_MESSAGE_LENGTH
  );
}

export function buildRequest(state: CaseState): ChatRequest {
  const turn = state.turns[state.turns.length - 1];
  const history: ChatRequest['history'] = [];
  if (state.turns.length === 2) {
    history.push({ role: 'user', content: state.turns[0].message });
    const question = state.turns[0].result?.question;
    if (question) history.push({ role: 'assistant', content: question });
  }
  return { species: state.species ?? 'other', message: turn.message, history };
}

function updateCurrent(state: CaseState, update: (turn: Turn) => Turn): Turn[] {
  return state.turns.map((turn, i) => (i === state.turns.length - 1 ? update(turn) : turn));
}

function withStage(turn: Turn, stage: Stage): Turn {
  return turn.stages.includes(stage) ? turn : { ...turn, stages: [...turn.stages, stage] };
}

function sawProgress(turn: Turn): boolean {
  return turn.stages.includes('retrieving') || turn.stages.includes('generating');
}

// Once an emergency action is shown it stays; later events never downgrade it.
function pin(
  current: PinnedEmergency | null,
  nextAction: string,
  details: { reason: string | null; sources: Source[]; instant: boolean },
  route?: ChatResponse['route'],
): PinnedEmergency | null {
  if (toneFor(nextAction, route) !== 'emergency') return current;
  return { action: nextAction, ...details, reason: details.reason ?? current?.reason ?? null };
}

function rollBack(state: CaseState, notice: Notice): CaseState {
  const last = state.turns[state.turns.length - 1];
  const turns = state.turns.slice(0, -1);
  return { ...state, turns, draft: last.message, notice, phase: turns.length ? 'awaiting_reply' : 'start' };
}

function applyEvent(state: CaseState, event: StreamEvent): CaseState {
  const turn = state.turns[state.turns.length - 1];
  switch (event.type) {
    case 'section': {
      const updated = withStage({ ...turn, action: event.data }, 'action');
      const emergency = state.emergency ?? pin(null, event.data.next_action, {
        reason: null, sources: event.data.sources, instant: !sawProgress(updated),
      });
      return { ...state, turns: updateCurrent(state, () => updated), emergency };
    }
    case 'status': {
      const emergency = state.emergency && { ...state.emergency, instant: false };
      return { ...state, turns: updateCurrent(state, (t) => withStage(t, event.data.stage)), emergency };
    }
    case 'final':
    case 'error': {
      const failed = event.type === 'error';
      const result = event.data;
      const emergency = pin(state.emergency, result.next_action, {
        reason: result.reason, sources: result.sources, instant: !sawProgress(turn),
      }, result.route) ?? state.emergency;
      const followup = !failed && !emergency && result.route === 'ask_followup' && state.turns.length === 1;
      return {
        ...state,
        turns: updateCurrent(state, (t) => ({
          ...t,
          result,
          failure: failed ? 'error' : null,
          errorType: failed ? event.data.error_type : null,
        })),
        emergency,
        phase: followup ? 'awaiting_reply' : 'complete',
      };
    }
  }
}

export function caseReducer(state: CaseState, action: CaseAction): CaseState {
  switch (action.type) {
    case 'selectSpecies':
      return state.phase === 'start' ? { ...state, species: action.species } : state;
    case 'editDraft':
      return { ...state, draft: action.text };
    case 'send':
      if (!canSend(state)) return state;
      return {
        ...state,
        phase: 'streaming',
        draft: '',
        notice: null,
        turns: [
          ...state.turns,
          { message: state.draft.trim(), stages: [], action: null, result: null, failure: null, errorType: null },
        ],
      };
    case 'event':
      return state.phase === 'streaming' ? applyEvent(state, action.event) : state;
    case 'ended':
      if (state.phase !== 'streaming') return state;
      return { ...state, phase: 'complete', turns: updateCurrent(state, (t) => ({ ...t, failure: action.outcome })) };
    case 'invalid':
      return state.phase === 'streaming' ? rollBack(state, 'invalid') : state;
    case 'stopped':
      if (state.phase !== 'streaming') return state;
      return state.emergency ? { ...state, phase: 'complete' } : rollBack(state, 'stopped');
    case 'reset':
      return initialState;
  }
}
