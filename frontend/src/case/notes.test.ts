import { expect, test } from 'vitest';
import { buildVetNotes, splitSourceTitle, uniqueSources } from './notes';
import { caseReducer, initialState, type CaseAction } from './reducer';
import { CORNELL, FDA_MEDS, final } from '../test/fixtures';

const run = (...actions: CaseAction[]) => actions.reduce(caseReducer, initialState);

test('splitSourceTitle splits on the first " | "', () => {
  expect(splitSourceTitle('Urgent Care | Cornell University Hospital for Animals')).toEqual({
    name: 'Urgent Care',
    publisher: 'Cornell University Hospital for Animals',
  });
  expect(splitSourceTitle('Plain title')).toEqual({ name: 'Plain title', publisher: null });
});

test('uniqueSources keeps the first source per URL', () => {
  const sameUrl = { ...CORNELL, id: 'prep_symptom_timeline' };
  expect(uniqueSources([CORNELL, FDA_MEDS, sameUrl])).toEqual([CORNELL, FDA_MEDS]);
});

test('buildVetNotes for a two-turn case', () => {
  const state = run(
    { type: 'selectSpecies', species: 'cat' },
    { type: 'editDraft', text: "She's hiding and not eating." },
    { type: 'send' },
    { type: 'event', event: { type: 'final', data: final({ route: 'ask_followup', question: 'Any vomiting?' }) } },
    { type: 'editDraft', text: 'No vomiting.' },
    { type: 'send' },
    {
      type: 'event',
      event: { type: 'final', data: final({ reason: 'Call your vet today.', sources: [CORNELL, { ...CORNELL, id: 'x' }] }) },
    },
  );
  expect(buildVetNotes(state)).toBe(
    [
      'Pet: Cat',
      "What I noticed: She's hiding and not eating.",
      'Mallow asked: Any vomiting?',
      'My answer: No vomiting.',
      'Next step: Contact a veterinarian for guidance on the next step.',
      'Why: Call your vet today.',
      'Sources:',
      '- Urgent Care (Cornell University Hospital for Animals): https://www.vet.cornell.edu/hospitals/services/urgent-care',
      'From Mallow, a demo. Not veterinary advice.',
    ].join('\n'),
  );
});

test('buildVetNotes for a one-turn case without sources, species other', () => {
  const state = run(
    { type: 'selectSpecies', species: 'other' },
    { type: 'editDraft', text: 'My rabbit is sneezing.' },
    { type: 'send' },
    { type: 'event', event: { type: 'final', data: final({ reason: 'This demo supports cats and dogs only.' }) } },
  );
  expect(buildVetNotes(state)).toBe(
    [
      'Pet: Another animal',
      'What I noticed: My rabbit is sneezing.',
      'Next step: Contact a veterinarian for guidance on the next step.',
      'Why: This demo supports cats and dogs only.',
      'From Mallow, a demo. Not veterinary advice.',
    ].join('\n'),
  );
});
