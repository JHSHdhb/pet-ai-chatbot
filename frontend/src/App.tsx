import { useEffect, useRef } from 'react';
import { canSend } from './case/reducer';
import { useCase } from './case/useCase';
import { CaseCompleteBar, ReplyComposer } from './components/Composer';
import { Header } from './components/Header';
import { Sidebar } from './components/Sidebar';
import { StartScreen } from './components/StartScreen';
import { Thread } from './components/Thread';
import './components/Shell.css';

export default function App({ fetchImpl }: { fetchImpl?: typeof fetch }) {
  const { state, selectSpecies, editDraft, send, stop, reset } = useCase(fetchImpl);
  const scrollRef = useRef<HTMLDivElement>(null);
  const replyRef = useRef<HTMLTextAreaElement>(null);
  const previousPhase = useRef(state.phase);
  const sendable = canSend(state);

  // Keep the newest content in view as events arrive.
  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [state]);

  // Move focus to what changed: the answer when a case ends, the reply box
  // after a question or Stop. Starting over focuses the start screen field.
  useEffect(() => {
    const from = previousPhase.current;
    previousPhase.current = state.phase;
    if (from === state.phase) return;
    if (state.phase === 'complete') {
      // An emergency always takes focus; otherwise the newest card does.
      const root = scrollRef.current;
      const emergency = state.emergency && root?.querySelector<HTMLElement>('.emergency [data-focus-target]');
      const targets = root?.querySelectorAll<HTMLElement>('[data-focus-target]');
      (emergency || targets?.[targets.length - 1])?.focus();
    } else if (state.phase === 'awaiting_reply') {
      replyRef.current?.focus();
    } else if (state.phase === 'start' && from === 'streaming') {
      document.querySelector<HTMLTextAreaElement>('.start-input')?.focus();
    }
  }, [state.phase]);

  return (
    <div className="app">
      <Sidebar state={state} />
      <main className="main">
        <Header state={state} onNewCase={reset} />
        {state.phase === 'start' ? (
          <StartScreen
            species={state.species}
            draft={state.draft}
            notice={state.notice}
            canSend={sendable}
            onSpecies={selectSpecies}
            onDraft={editDraft}
            onSend={send}
          />
        ) : (
          <>
            <div className="scroll" ref={scrollRef}>
              <Thread state={state} onStop={stop} />
            </div>
            {state.phase === 'awaiting_reply' && (
              <ReplyComposer
                ref={replyRef}
                draft={state.draft}
                notice={state.notice}
                canSend={sendable}
                onDraft={editDraft}
                onSend={send}
              />
            )}
            {state.phase === 'complete' && <CaseCompleteBar onNewCase={reset} />}
          </>
        )}
      </main>
    </div>
  );
}
