import type { CaseState } from '../case/reducer';
import { CatArt, DogArt, Icon, Mascot, OtherArt } from './Art';

type StepState = 'done' | 'current' | 'todo' | 'skipped';

const SPECIES = {
  cat: { label: 'Cat', art: <CatArt size={44} /> },
  dog: { label: 'Dog', art: <DogArt size={44} /> },
  other: { label: 'Another animal', art: <OtherArt size={40} /> },
} as const;

function stepStates(state: CaseState): [StepState, StepState, StepState] {
  const first = state.turns[0];
  const asked = first?.result?.route === 'ask_followup' && !first.failure;
  const describe: StepState = state.phase === 'start' && !first ? 'current' : 'done';
  let question: StepState = 'todo';
  if (asked) question = state.turns.length === 2 ? 'done' : 'current';
  else if (first?.result || first?.failure) question = 'skipped';
  const next: StepState = state.phase === 'complete' ? 'done' : state.phase === 'streaming' ? 'current' : 'todo';
  return [describe, question, next];
}

const STEPS = [
  { title: 'Describe what you see', note: 'In your own words' },
  { title: 'Answer one question', note: 'Only if Mallow needs it' },
  { title: 'Get your next step', note: 'With the sources behind it' },
];

export function Sidebar({ state }: { state: CaseState }) {
  const states = stepStates(state);
  const pet = state.species ? SPECIES[state.species] : null;
  return (
    <aside className="sidebar">
      <div className="brand">
        <Mascot size={46} />
        <div>
          <p className="brand-name">Mallow</p>
          <p className="brand-tag">Pet check-in helper</p>
        </div>
      </div>

      <h2 className="side-heading">Checking on</h2>
      <div className="pet-chip">
        <span className="pet-face">{pet ? pet.art : <Icon name="question" size={22} />}</span>
        <div>
          <p className="pet-name">{pet ? pet.label : 'Not chosen yet'}</p>
          <p className="pet-note">{state.phase === 'start' ? 'Choose a pet to begin' : 'To switch pets, start a new case'}</p>
        </div>
      </div>

      <h2 className="side-heading" id="steps-heading">
        How a check-in works
      </h2>
      <ol className="steps" aria-labelledby="steps-heading">
        {STEPS.map((step, i) => (
          <li key={step.title} className={`is-${states[i]}`} aria-current={states[i] === 'current' ? 'step' : undefined}>
            <span className="step-dot" aria-hidden="true">
              {states[i] === 'done' ? <Icon name="check" size={14} /> : states[i] === 'skipped' ? '–' : i + 1}
            </span>
            <span>
              <span className="step-title">{step.title}</span>
              <span className="step-note">{states[i] === 'skipped' ? 'Skipped' : step.note}</span>
            </span>
          </li>
        ))}
      </ol>

      <div className="side-sos">
        <p className="side-sos-title">
          <Icon name="cross" size={20} />
          Don't wait on a chat
        </p>
        <p>If your pet is struggling to breathe, has collapsed, or can't pee, go to an emergency vet now.</p>
      </div>
      <p className="side-fine">Mallow is a demo built on synthetic cases. It doesn't diagnose or prescribe.</p>
    </aside>
  );
}
