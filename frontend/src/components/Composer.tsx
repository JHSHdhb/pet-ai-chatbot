import { forwardRef, useId } from 'react';
import { MAX_MESSAGE_LENGTH, type Notice } from '../case/reducer';
import { Icon, PawIcon } from './Art';
import { sendOnEnter } from './keys';
import { NOTICE_TEXT } from './StartScreen';

interface ReplyComposerProps {
  draft: string;
  notice: Notice;
  canSend: boolean;
  onDraft(text: string): void;
  onSend(): void;
}

export const ReplyComposer = forwardRef<HTMLTextAreaElement, ReplyComposerProps>(function ReplyComposer(
  { draft, notice, canSend, onDraft, onSend },
  ref,
) {
  const id = useId();
  return (
    <div className="composer">
      {notice && (
        <p className="notice composer-notice" role="status">
          {NOTICE_TEXT[notice]}
        </p>
      )}
      <div className="composer-box">
        <label htmlFor={id} className="visually-hidden">
          Your answer
        </label>
        <textarea
          ref={ref}
          id={id}
          rows={1}
          maxLength={MAX_MESSAGE_LENGTH}
          placeholder="Type your answer"
          value={draft}
          onChange={(e) => onDraft(e.target.value)}
          onKeyDown={(e) => sendOnEnter(e, canSend, onSend)}
        />
        <button type="button" className="composer-send" disabled={!canSend} onClick={onSend} aria-label="Send answer">
          <Icon name="send" size={18} />
        </button>
      </div>
      <p className="composer-hint">Mallow asks one question at most, so this answer finishes the check-in.</p>
    </div>
  );
});

export function CaseCompleteBar({ onNewCase }: { onNewCase(): void }) {
  return (
    <div className="composer composer-done">
      <PawIcon size={34} color="#C7BEDA" />
      <p>
        <b>This check-in is complete.</b>
        <span>Mallow asks at most one follow-up per case, so a new question starts fresh.</span>
      </p>
      <button type="button" className="btn btn-ink" onClick={onNewCase}>
        <Icon name="plus" size={14} />
        Start a new case
      </button>
    </div>
  );
}
