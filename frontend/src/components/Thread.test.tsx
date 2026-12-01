import { render, screen } from '@testing-library/react';
import { expect, test } from 'vitest';
import { Thread } from './Thread';
import { caseReducer, initialState, type CaseAction } from '../case/reducer';
import type { StreamEvent } from '../api/types';
import { ACTIONS, CORNELL, action, final, status } from '../test/fixtures';

const run = (...actions: CaseAction[]) => actions.reduce(caseReducer, initialState);
const ev = (event: StreamEvent): CaseAction => ({ type: 'event', event });
const begin = (text: string): CaseAction[] => [
  { type: 'selectSpecies', species: 'cat' },
  { type: 'editDraft', text },
  { type: 'send' },
];

test('Thread renders a pinned emergency before the turns and no AnswerCard for an emergency result', () => {
  const state = run(
    ...begin('My cat cannot pee.'),
    ev({ type: 'section', data: action(ACTIONS.emergency, [CORNELL]) }),
    ev({ type: 'final', data: final({ route: 'emergency_now', next_action: ACTIONS.emergency, reason: 'You reported that your pet cannot pass urine.', sources: [CORNELL] }) }),
  );
  render(<Thread state={state} onStop={() => {}} />);
  const alert = screen.getByRole('alert');
  const bubble = screen.getByText('My cat cannot pee.');
  expect(alert.compareDocumentPosition(bubble) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(screen.queryByText('Your next step')).not.toBeInTheDocument();
});

test('Thread renders a contact card for an interrupted turn', () => {
  const state = run(...begin('My cat is sneezing.'), { type: 'ended', outcome: 'interrupted' });
  render(<Thread state={state} onStop={() => {}} />);
  expect(screen.getByRole('heading', { name: ACTIONS.contact })).toBeInTheDocument();
  expect(screen.getByText('The connection dropped before Mallow finished.')).toBeInTheDocument();
});

test('Thread shows the action strip and paw trail while streaming', () => {
  const state = run(
    ...begin('Should I bring vaccination records?'),
    ev({ type: 'section', data: action(ACTIONS.contact) }),
    ev({ type: 'status', data: status('retrieving') }),
  );
  render(<Thread state={state} onStop={() => {}} />);
  expect(screen.getByText(ACTIONS.contact)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Stop' })).toBeInTheDocument();
});

test('Thread shows the question card with its action after a follow-up', () => {
  const state = run(
    ...begin('My cat is straining in the litter box.'),
    ev({ type: 'final', data: final({ route: 'ask_followup', next_action: ACTIONS.urgent, question: 'Is any urine coming out?' }) }),
  );
  render(<Thread state={state} onStop={() => {}} />);
  expect(screen.getByText('One quick question')).toBeInTheDocument();
  expect(screen.getByText('Is any urine coming out?')).toBeInTheDocument();
  expect(screen.getByText(ACTIONS.urgent).closest('.action-strip')).toHaveClass('tone-urgent');
});

test('Thread is a polite live log and user bubbles carry the wrapping class', () => {
  const state = run(...begin('x'.repeat(300)));
  render(<Thread state={state} onStop={() => {}} />);
  expect(screen.getByRole('log')).toHaveAttribute('aria-live', 'polite');
  expect(screen.getByText('x'.repeat(300))).toHaveClass('bubble-user');
});

test('a dropped stream after an urgent action keeps the urgent action', () => {
  const state = run(
    ...begin('My cat is straining in the litter box.'),
    ev({ type: 'section', data: action(ACTIONS.urgent) }),
    { type: 'ended', outcome: 'interrupted' },
  );
  render(<Thread state={state} onStop={() => {}} />);
  expect(screen.getByRole('heading', { name: ACTIONS.urgent })).toBeInTheDocument();
  expect(screen.getByRole('article')).toHaveClass('tone-urgent');
});

test('a failed turn under a pinned emergency adds no contact card', () => {
  const state = run(
    ...begin('My cat cannot pee.'),
    ev({ type: 'section', data: action(ACTIONS.emergency, [CORNELL]) }),
    { type: 'ended', outcome: 'interrupted' },
  );
  render(<Thread state={state} onStop={() => {}} />);
  expect(screen.getByRole('alert')).toBeInTheDocument();
  expect(screen.queryByText('Your next step')).not.toBeInTheDocument();
});
