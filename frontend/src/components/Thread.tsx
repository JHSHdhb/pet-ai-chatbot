import type { ReactNode } from 'react';
import type { ChatResponse } from '../api/types';
import { buildVetNotes, uniqueSources } from '../case/notes';
import type { CaseState, Turn } from '../case/reducer';
import { CONTACT_ACTION, toneFor } from '../case/tones';
import { Mascot } from './Art';
import { ActionStrip, AnswerCard, EmergencyCard, QuestionCard } from './Cards';
import { PawTrail, ProgressPill } from './Progress';
import './Thread.css';

const UNAVAILABLE: ChatResponse = {
  route: 'contact_vet',
  next_action: CONTACT_ACTION,
  reason: 'An assessment is unavailable. A veterinarian can advise on the next step.',
  question: null,
  source_ids: [],
  sources: [],
  request_id: '',
};

function BotRow({ children, avatar = true }: { children: ReactNode; avatar?: boolean }) {
  return (
    <div className="bot-row">
      {avatar ? <Mascot size={40} className="bot-avatar" /> : <span className="bot-avatar" />}
      <div className="bot-body">{children}</div>
    </div>
  );
}

interface TurnReplyProps {
  turn: Turn;
  live: boolean;
  pinned: boolean;
  notes: string;
  onStop(): void;
}

function TurnReply({ turn, live, pinned, notes, onStop }: TurnReplyProps) {
  if (live) {
    const showStrip = turn.action && toneFor(turn.action.next_action) !== 'emergency';
    return (
      <>
        {showStrip && (
          <BotRow>
            <ActionStrip action={turn.action!.next_action} />
          </BotRow>
        )}
        <BotRow avatar={!showStrip}>
          <PawTrail stages={turn.stages} onStop={onStop} />
        </BotRow>
      </>
    );
  }
  if (!turn.result && !turn.failure) return null;

  // A dropped stream keeps whatever action the server had already established.
  const result = turn.result ?? { ...UNAVAILABLE, next_action: turn.action?.next_action ?? CONTACT_ACTION };
  const progressed = turn.stages.includes('retrieving') || turn.stages.includes('generating');
  let reply: ReactNode;
  if (!turn.failure && result.route === 'ask_followup' && result.question) {
    reply = <QuestionCard question={result.question} action={result.next_action} />;
  } else if (toneFor(result.next_action, result.route) === 'emergency' || (pinned && turn.failure)) {
    reply = null; // The pinned emergency card carries it; never add a calmer card beneath.
  } else {
    reply = <AnswerCard response={result} failure={turn.failure} errorType={turn.errorType} notes={notes} />;
  }
  return (
    <>
      {progressed && !turn.failure && (
        <BotRow avatar={false}>
          <ProgressPill sourceCount={uniqueSources(result.sources).length} />
        </BotRow>
      )}
      {reply && <BotRow>{reply}</BotRow>}
    </>
  );
}

export function Thread({ state, onStop }: { state: CaseState; onStop(): void }) {
  const notes = buildVetNotes(state);
  const last = state.turns.length - 1;
  return (
    <div className="thread" role="log" aria-live="polite" aria-label="Check-in conversation">
      {state.emergency && (
        <div className="pinned">
          <EmergencyCard emergency={state.emergency} />
        </div>
      )}
      {state.turns.map((turn, i) => (
        <div className="turn" key={i}>
          <p className="bubble-user">{turn.message}</p>
          <TurnReply
            turn={turn}
            live={state.phase === 'streaming' && i === last}
            pinned={state.emergency !== null}
            notes={notes}
            onStop={onStop}
          />
        </div>
      ))}
    </div>
  );
}
