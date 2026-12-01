import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, test } from 'vitest';
import App from './App';
import { createFakeServer, frame } from './test/fakeServer';
import { ACTIONS, CORNELL, FDA_MEDS, action, error, final, status } from './test/fixtures';

async function startCase(species: 'Cat' | 'Dog', text: string) {
  const server = createFakeServer();
  const user = userEvent.setup();
  render(<App fetchImpl={server.fetch} />);
  await user.click(screen.getByRole('radio', { name: species }));
  await user.type(screen.getByRole('textbox', { name: "What's happening right now?" }), text);
  await user.click(screen.getByRole('button', { name: 'Start check-in' }));
  return { server, user };
}

const push = (server: ReturnType<typeof createFakeServer>, i: number, ...frames: string[]) =>
  act(() => frames.forEach((f) => server.requests[i].push(f)));

describe('App', () => {
  test('emergency flow: pick Cat, describe, send → pinned emergency card, "Start a new case" bar', async () => {
    const { server } = await startCase('Cat', 'My cat cannot pee.');
    expect(server.requests[0].body).toEqual({ species: 'cat', message: 'My cat cannot pee.', history: [] });
    push(
      server,
      0,
      frame('section', action(ACTIONS.emergency, [CORNELL]), 1),
      frame('final', final({ route: 'emergency_now', next_action: ACTIONS.emergency, reason: 'You reported that your pet cannot pass urine.', sources: [CORNELL] }), 2),
    );
    const alert = await screen.findByRole('alert');
    expect(within(alert).getByRole('heading', { name: ACTIONS.emergency })).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: 'Start a new case' })).toBeInTheDocument();
    expect(screen.getByText('This check-in is complete.')).toBeInTheDocument();
  });

  test('two-turn flow: vague first message → question card + reply composer → reply → answer card with sources', async () => {
    const { server, user } = await startCase('Dog', 'My dog seems unwell.');
    push(server, 0, frame('final', final({ route: 'ask_followup', reason: 'Unclear.', question: 'What symptoms are you seeing right now?' })));
    expect(await screen.findByText('What symptoms are you seeing right now?')).toBeInTheDocument();

    const reply = screen.getByRole('textbox', { name: 'Your answer' });
    await user.type(reply, 'He ate my vitamins.{Enter}');
    await waitFor(() => expect(server.requests).toHaveLength(2));
    expect(server.requests[1].body).toEqual({
      species: 'dog',
      message: 'He ate my vitamins.',
      history: [
        { role: 'user', content: 'My dog seems unwell.' },
        { role: 'assistant', content: 'What symptoms are you seeing right now?' },
      ],
    });

    push(
      server,
      1,
      frame('section', action(ACTIONS.contact), 1),
      frame('status', status('retrieving'), 2),
      frame('status', status('generating'), 3),
      frame('final', final({ reason: 'Call your vet and bring a medication list.', sources: [FDA_MEDS] }), 4),
    );
    expect(await screen.findByRole('heading', { name: ACTIONS.contact })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Veterinary Medication Errors/ })).toHaveAttribute('href', FDA_MEDS.url);
    expect(screen.getByText('Read 1 vet note and checked the answer')).toBeInTheDocument();
    expect(screen.queryByRole('textbox', { name: 'Your answer' })).not.toBeInTheDocument();
  });

  test('streaming shows the action strip and paw trail; Stop returns to the start screen with text and species restored', async () => {
    const { server, user } = await startCase('Dog', 'Should I bring vaccination records?');
    push(server, 0, frame('section', action(ACTIONS.contact), 1), frame('status', status('retrieving'), 2));
    expect(await screen.findByText(ACTIONS.contact)).toBeInTheDocument();
    expect(screen.getByText('Reading vet notes').closest('li')).toHaveAttribute('aria-current', 'step');

    await user.click(screen.getByRole('button', { name: 'Stop' }));
    expect(server.requests[0].signal.aborted).toBe(true);
    expect(await screen.findByText('Stopped before Mallow finished. Nothing was answered.')).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: 'Dog' })).toBeChecked();
    expect(screen.getByRole('textbox', { name: "What's happening right now?" })).toHaveValue('Should I bring vaccination records?');
  });

  test('New case during a stream aborts it and shows the start screen', async () => {
    const { server, user } = await startCase('Cat', 'My cat is sneezing.');
    await user.click(screen.getByRole('button', { name: 'New case' }));
    expect(server.requests[0].signal.aborted).toBe(true);
    expect(screen.getByRole('heading', { name: 'Who are we checking on?' })).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: 'Cat' })).not.toBeChecked();
    expect(screen.getByRole('textbox', { name: "What's happening right now?" })).toHaveValue('');
  });

  test('error event shows the contact card with its failure line', async () => {
    const { server } = await startCase('Dog', 'Is my dog okay?');
    push(server, 0, frame('section', action(ACTIONS.contact), 1), frame('error', error({ error_type: 'provider_timeout' }), 2));
    expect(await screen.findByText("Mallow couldn't finish in time.")).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: ACTIONS.contact })).toBeInTheDocument();
  });

  test('sidebar marks step 2 "Skipped" for a one-turn case', async () => {
    const { server } = await startCase('Dog', 'Should I bring vaccination records?');
    push(server, 0, frame('final', final({ sources: [CORNELL] })));
    const steps = await screen.findByRole('list', { name: 'How a check-in works' });
    await waitFor(() => expect(within(steps).getByText('Skipped')).toBeInTheDocument());
  });

  test('a two-turn emergency moves focus to the emergency heading', async () => {
    const { server, user } = await startCase('Cat', 'My cat is straining to pee.');
    push(server, 0, frame('final', final({ route: 'ask_followup', next_action: ACTIONS.urgent, question: 'Is any urine coming out?' })));
    const reply = await screen.findByRole('textbox', { name: 'Your answer' });
    await user.type(reply, 'No, nothing is coming out.{Enter}');
    await waitFor(() => expect(server.requests).toHaveLength(2));
    push(
      server,
      1,
      frame('section', action(ACTIONS.emergency, [CORNELL]), 1),
      frame('final', final({ route: 'emergency_now', next_action: ACTIONS.emergency, reason: 'You reported that your pet cannot pass urine.', sources: [CORNELL] }), 2),
    );
    const alert = await screen.findByRole('alert');
    await waitFor(() => expect(within(alert).getByRole('heading', { name: ACTIONS.emergency })).toHaveFocus());
  });

  test('the answer heading receives focus when the case completes', async () => {
    const { server } = await startCase('Dog', 'Should I bring vaccination records?');
    push(server, 0, frame('final', final({ sources: [CORNELL] })));
    await waitFor(() => expect(screen.getByRole('heading', { name: ACTIONS.contact })).toHaveFocus());
  });
});
