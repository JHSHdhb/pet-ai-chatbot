import { useId } from 'react';
import type { Species } from '../api/types';
import { MAX_MESSAGE_LENGTH, type Notice } from '../case/reducer';
import { CatArt, DogArt, Icon, Mascot, OtherArt, PawIcon } from './Art';
import { sendOnEnter } from './keys';
import './StartScreen.css';

export const NOTICE_TEXT: Record<Exclude<Notice, null>, string> = {
  stopped: 'Stopped before Mallow finished. Nothing was answered.',
  invalid: "Mallow couldn't read that message. Keep it under 2,000 characters and try again.",
};

const CHIPS = [
  { label: 'Ate something odd', text: 'I think my pet ate something it shouldn’t have. ' },
  { label: 'Getting ready for a vet visit', text: 'We have a vet visit coming up. What should I bring?' },
  { label: 'Litter box trouble', text: 'My cat keeps going to the litter box and ' },
];

interface StartScreenProps {
  species: Species | null;
  draft: string;
  notice: Notice;
  canSend: boolean;
  onSpecies(species: Species): void;
  onDraft(text: string): void;
  onSend(): void;
}

export function StartScreen({ species, draft, notice, canSend, onSpecies, onDraft, onSend }: StartScreenProps) {
  const headingId = useId();
  const fieldId = useId();

  const option = (value: Species, label: string, art: React.ReactNode, small = false) => (
    <label className={`species-card${small ? ' species-card-small' : ''}${species === value ? ' is-on' : ''}`}>
      <input
        type="radio"
        name="species"
        value={value}
        className="visually-hidden"
        checked={species === value}
        onChange={() => onSpecies(value)}
      />
      {species === value && (
        <span className="species-check">
          <Icon name="check" size={14} />
        </span>
      )}
      {art}
      <span className="species-name">{label}</span>
    </label>
  );

  return (
    <section className="start">
      <div className="start-inner">
        <div className="start-hello">
          <Mascot size={44} />
          <p>Hi, I'm Mallow. Let's figure out your next step.</p>
        </div>
        <h1 id={headingId} className="start-title">
          Who are we checking on?
        </h1>

        <div role="radiogroup" aria-labelledby={headingId} className="species">
          {option('cat', 'Cat', <CatArt size={120} />)}
          {option('dog', 'Dog', <DogArt size={120} />)}
          {option('other', 'Another animal', <OtherArt size={44} />, true)}
        </div>
        <p className="species-note">Mallow covers cats and dogs. For other animals it still checks for emergencies.</p>

        <label htmlFor={fieldId} className="field-label">
          What's happening right now?
        </label>
        <textarea
          id={fieldId}
          className="start-input"
          rows={3}
          maxLength={MAX_MESSAGE_LENGTH}
          placeholder="For example: she keeps going to the litter box but nothing comes out"
          value={draft}
          onChange={(e) => onDraft(e.target.value)}
          onKeyDown={(e) => sendOnEnter(e, canSend, onSend)}
        />
        <div className="chips">
          {CHIPS.map((chip) => (
            <button key={chip.label} type="button" className="chip" onClick={() => onDraft(chip.text)}>
              {chip.label}
            </button>
          ))}
        </div>

        {notice && (
          <p className="notice" role="status">
            {NOTICE_TEXT[notice]}
          </p>
        )}

        <button type="button" className="start-send btn-ink" disabled={!canSend} onClick={onSend}>
          <PawIcon size={20} color="#F7C5D2" />
          Start check-in
        </button>
        <p className="start-hint">Enter to send, Shift + Enter for a new line</p>

        <p className="start-sos">
          <Icon name="cross" size={20} />
          <span>Breathing trouble, collapse, or can't pee? Go to an emergency vet now. Mallow isn't a vet.</span>
        </p>
      </div>
    </section>
  );
}
