import { useEffect, useState } from 'react';
import type { ChatResponse, Source } from '../api/types';
import type { Failure, PinnedEmergency } from '../case/reducer';
import { splitSourceTitle, uniqueSources } from '../case/notes';
import { toneFor } from '../case/tones';
import { Icon } from './Art';

const MAP_SEARCH = 'https://www.google.com/maps/search/emergency+vet+near+me';
const COPY_FAILED = "Couldn't copy. Select the text instead.";

const UNAVAILABLE_NOTES = new Set(['index_not_built', 'stale_index', 'corrupt_index', 'retrieval_failed']);

function failureLine(failure: Failure | null, errorType: string | null): string | null {
  if (failure === 'interrupted') return 'The connection dropped before Mallow finished.';
  if (failure === 'network') return "Mallow couldn't reach the server.";
  if (failure !== 'error') return null;
  if (errorType === 'provider_timeout') return "Mallow couldn't finish in time.";
  if (errorType && UNAVAILABLE_NOTES.has(errorType)) return "Mallow's vet notes aren't available right now.";
  return "Mallow couldn't finish this answer.";
}

export function ActionStrip({ action, prefix }: { action: string; prefix?: string }) {
  return (
    <p className={`action-strip tone-${toneFor(action)}`}>
      <Icon name="phone" size={14} />
      <span>
        {prefix && <span className="action-prefix">{prefix} </span>}
        <span>{action}</span>
      </span>
    </p>
  );
}

export function QuestionCard({ question, action }: { question: string; action: string }) {
  return (
    <div className="question-card">
      <p className="card-label">
        <Icon name="question" size={14} />
        One quick question
      </p>
      <h3 className="question-text" tabIndex={-1} data-focus-target>
        {question}
      </h3>
      <ActionStrip action={action} prefix="Meanwhile:" />
    </div>
  );
}

function SourceChips({ sources }: { sources: Source[] }) {
  const unique = uniqueSources(sources);
  if (!unique.length) return null;
  return (
    <ol className="sources" aria-label="Sources">
      {unique.map((source, i) => {
        const { name, publisher } = splitSourceTitle(source.title);
        return (
          <li key={source.url}>
            <a className="source" href={source.url} target="_blank" rel="noopener noreferrer">
              <span className="source-n" aria-hidden="true">{i + 1}</span>
              <b>{name}</b>
              {publisher && <span>{publisher}</span>}
              <Icon name="ext" size={13} />
            </a>
          </li>
        );
      })}
    </ol>
  );
}

function CopyNotes({ notes }: { notes: string }) {
  const [state, setState] = useState<'idle' | 'copied' | 'failed'>('idle');

  useEffect(() => {
    if (state !== 'copied') return;
    const timer = setTimeout(() => setState('idle'), 2000);
    return () => clearTimeout(timer);
  }, [state]);

  const copy = async () => {
    try {
      if (!navigator.clipboard) throw new Error('Clipboard unavailable');
      await navigator.clipboard.writeText(notes);
      setState('copied');
    } catch {
      setState('failed');
    }
  };

  return (
    <div className="copy">
      <button type="button" className="btn" onClick={copy}>
        <Icon name={state === 'copied' ? 'check' : 'copy'} size={14} />
        {state === 'copied' ? 'Copied' : 'Copy notes for your vet'}
      </button>
      {state === 'idle' && <span className="copy-hint">A short case summary to paste or read out</span>}
      {state === 'failed' && (
        <>
          <span className="copy-hint" role="status">{COPY_FAILED}</span>
          <textarea className="copy-fallback" readOnly value={notes} aria-label="Notes for your vet" rows={6} />
        </>
      )}
    </div>
  );
}

interface AnswerCardProps {
  response: ChatResponse;
  failure: Failure | null;
  errorType: string | null;
  notes: string;
}

export function AnswerCard({ response, failure, errorType, notes }: AnswerCardProps) {
  const line = failureLine(failure, errorType);
  return (
    <article className={`answer tone-${toneFor(response.next_action, response.route)}`}>
      <header className="answer-head">
        <p className="card-label">
          <Icon name="phone" size={14} />
          Your next step
        </p>
        <h3 tabIndex={-1} data-focus-target>
          {response.next_action}
        </h3>
      </header>
      <div className="answer-body">
        {line && <p className="failure-line">{line}</p>}
        <p>{response.reason}</p>
        <SourceChips sources={response.sources} />
        <CopyNotes notes={notes} />
      </div>
    </article>
  );
}

export function EmergencyCard({ emergency }: { emergency: PinnedEmergency }) {
  return (
    <section className="emergency" role="alert">
      <p className="emergency-label">
        <Icon name="cross" size={20} />
        Emergency
      </p>
      <h2 tabIndex={-1} data-focus-target>
        {emergency.action}
      </h2>
      {emergency.reason && <p className="emergency-reason">{emergency.reason}</p>}
      <a className="emergency-go" href={MAP_SEARCH} target="_blank" rel="noopener noreferrer">
        <Icon name="pin" size={18} />
        Find emergency vets nearby
      </a>
      {uniqueSources(emergency.sources).map((source) => {
        const { name, publisher } = splitSourceTitle(source.title);
        return (
          <a key={source.url} className="emergency-source" href={source.url} target="_blank" rel="noopener noreferrer">
            <Icon name="ext" size={14} />
            <span>Source: {publisher ? `${name}, ${publisher}` : name}</span>
          </a>
        );
      })}
      {emergency.instant && (
        <p className="emergency-instant">
          This answer came straight from Mallow's emergency checklist, so it didn't wait for the AI.
        </p>
      )}
    </section>
  );
}
