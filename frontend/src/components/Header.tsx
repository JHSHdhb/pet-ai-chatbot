import type { CaseState } from '../case/reducer';
import { Icon, Mascot } from './Art';

const SUBTITLE = { cat: 'Cat check-in', dog: 'Dog check-in', other: 'Check-in for another animal' } as const;

export function Header({ state, onNewCase }: { state: CaseState; onNewCase(): void }) {
  const started = state.phase !== 'start';
  const title = started ? state.turns[0]?.message ?? 'New check-in' : 'New check-in';
  const subtitle = started && state.species ? SUBTITLE[state.species] : "Pick a pet and describe what's happening";
  return (
    <header className="topbar">
      <div className="topbar-brand">
        <Mascot size={34} />
        <span>Mallow</span>
      </div>
      <div className="topbar-text">
        <p className="topbar-title">{title}</p>
        <p className="topbar-sub">{subtitle}</p>
      </div>
      {started && (
        <button type="button" className="btn topbar-new" onClick={onNewCase}>
          <Icon name="plus" size={14} />
          New case
        </button>
      )}
    </header>
  );
}
