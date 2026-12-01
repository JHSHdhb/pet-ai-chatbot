import type { Stage } from '../case/reducer';
import { Icon, PawIcon } from './Art';

const STEPS: { stage: Stage; label: string }[] = [
  { stage: 'action', label: 'Next step ready' },
  { stage: 'retrieving', label: 'Reading vet notes' },
  { stage: 'generating', label: 'Writing your answer' },
];

type StepState = 'done' | 'current' | 'todo';

// Only events that actually arrived are shown; nothing is inferred or padded.
function stepStates(stages: Stage[]): StepState[] {
  const latest = stages.includes('generating') ? 2 : stages.includes('retrieving') ? 1 : -1;
  return STEPS.map(({ stage }, i) => {
    if (stage === 'action') return stages.includes('action') ? 'done' : 'todo';
    if (i === latest) return 'current';
    return i < latest ? 'done' : 'todo';
  });
}

export function PawTrail({ stages, onStop }: { stages: Stage[]; onStop(): void }) {
  const states = stepStates(stages);
  return (
    <div className="trail-card">
      <ol className="trail" aria-label="Mallow's progress">
        {STEPS.map(({ label }, i) => (
          <li key={label} className={`is-${states[i]}`} aria-current={states[i] === 'current' ? 'step' : undefined}>
            <span className="trail-paw">
              <PawIcon size={18} />
            </span>
            <span>{label}</span>
          </li>
        ))}
      </ol>
      <button type="button" className="btn trail-stop" onClick={onStop}>
        <Icon name="stop" size={14} />
        Stop
      </button>
    </div>
  );
}

export function ProgressPill({ sourceCount }: { sourceCount: number }) {
  const text =
    sourceCount === 0
      ? 'Checked the answer'
      : `Read ${sourceCount} vet ${sourceCount === 1 ? 'note' : 'notes'} and checked the answer`;
  return (
    <p className="progress-pill">
      <span className="progress-paws" aria-hidden="true">
        <PawIcon size={13} />
        <PawIcon size={13} />
        <PawIcon size={13} />
      </span>
      <span>{text}</span>
    </p>
  );
}
