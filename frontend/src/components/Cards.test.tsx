import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, test, vi } from 'vitest';
import { ActionStrip, AnswerCard, EmergencyCard } from './Cards';
import { ACTIONS, CORNELL, FDA_MEDS, final } from '../test/fixtures';

const RESPONSE = final({
  reason: 'A day of hiding and eating less is worth a call to your vet.',
  sources: [CORNELL, FDA_MEDS, { ...CORNELL, id: 'prep_symptom_timeline' }],
});

function mockClipboard(writeText: ((text: string) => Promise<void>) | undefined) {
  Object.defineProperty(navigator, 'clipboard', {
    configurable: true,
    value: writeText ? { writeText } : undefined,
  });
}

afterEach(() => mockClipboard(undefined));

describe('AnswerCard', () => {
  test('AnswerCard shows next_action as a heading and the reason', () => {
    render(<AnswerCard response={RESPONSE} failure={null} errorType={null} notes="" />);
    expect(screen.getByRole('heading', { name: ACTIONS.contact })).toBeInTheDocument();
    expect(screen.getByText('Your next step')).toBeInTheDocument();
    expect(screen.getByText(RESPONSE.reason)).toBeInTheDocument();
  });

  test('AnswerCard source chips split title and publisher, dedupe by URL, open in a new tab with rel noopener noreferrer', () => {
    render(<AnswerCard response={RESPONSE} failure={null} errorType={null} notes="" />);
    const links = screen.getAllByRole('link');
    expect(links).toHaveLength(2);
    expect(links[0]).toHaveAttribute('href', CORNELL.url);
    expect(links[0]).toHaveTextContent('Urgent Care');
    expect(links[0]).toHaveTextContent('Cornell University Hospital for Animals');
    expect(links[1]).toHaveTextContent('Veterinary Medication Errors');
    for (const link of links) {
      expect(link).toHaveAttribute('target', '_blank');
      expect(link).toHaveAttribute('rel', 'noopener noreferrer');
    }
  });

  test('Copy writes the notes to the clipboard and shows "Copied"', async () => {
    const writeText = vi.fn(() => Promise.resolve());
    mockClipboard(writeText);
    render(<AnswerCard response={RESPONSE} failure={null} errorType={null} notes="Pet: Cat" />);
    await userEvent.click(screen.getByRole('button', { name: 'Copy notes for your vet' }));
    expect(writeText).toHaveBeenCalledWith('Pet: Cat');
    expect(await screen.findByRole('button', { name: 'Copied' })).toBeInTheDocument();
  });

  test('Copy failure shows the fallback message without throwing', async () => {
    mockClipboard(() => Promise.reject(new Error('denied')));
    const { unmount } = render(<AnswerCard response={RESPONSE} failure={null} errorType={null} notes="x" />);
    await userEvent.click(screen.getByRole('button', { name: 'Copy notes for your vet' }));
    expect(await screen.findByText("Couldn't copy. Select the text instead.")).toBeInTheDocument();
    unmount();

    mockClipboard(undefined);
    render(<AnswerCard response={RESPONSE} failure={null} errorType={null} notes="x" />);
    await userEvent.click(screen.getByRole('button', { name: 'Copy notes for your vet' }));
    expect(await screen.findByText("Couldn't copy. Select the text instead.")).toBeInTheDocument();
  });

  test('AnswerCard failure line maps provider_timeout and falls back for unknown types', () => {
    const { rerender } = render(<AnswerCard response={RESPONSE} failure="error" errorType="provider_timeout" notes="" />);
    expect(screen.getByText("Mallow couldn't finish in time.")).toBeInTheDocument();
    rerender(<AnswerCard response={RESPONSE} failure="error" errorType="index_not_built" notes="" />);
    expect(screen.getByText("Mallow's vet notes aren't available right now.")).toBeInTheDocument();
    rerender(<AnswerCard response={RESPONSE} failure="error" errorType="model_refusal" notes="" />);
    expect(screen.getByText("Mallow couldn't finish this answer.")).toBeInTheDocument();
    rerender(<AnswerCard response={RESPONSE} failure="interrupted" errorType={null} notes="" />);
    expect(screen.getByText('The connection dropped before Mallow finished.')).toBeInTheDocument();
    rerender(<AnswerCard response={RESPONSE} failure="network" errorType={null} notes="" />);
    expect(screen.getByText("Mallow couldn't reach the server.")).toBeInTheDocument();
  });

  test('AnswerCard header uses the urgent tone for the urgent action', () => {
    render(<AnswerCard response={final({ next_action: ACTIONS.urgent })} failure={null} errorType={null} notes="" />);
    expect(screen.getByRole('article')).toHaveClass('tone-urgent');
  });
});

describe('EmergencyCard', () => {
  const emergency = { action: ACTIONS.emergency, reason: 'You reported that your pet cannot pass urine.', sources: [CORNELL], instant: true };

  test('EmergencyCard has role alert, the map link, and the instant note only when instant', () => {
    const { rerender } = render(<EmergencyCard emergency={emergency} />);
    expect(screen.getByRole('alert')).toHaveTextContent(ACTIONS.emergency);
    expect(screen.getByText(emergency.reason)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Find emergency vets nearby' })).toHaveAttribute(
      'href',
      'https://www.google.com/maps/search/emergency+vet+near+me',
    );
    expect(screen.getByRole('link', { name: /Urgent Care/ })).toHaveAttribute('href', CORNELL.url);
    expect(screen.getByText(/emergency checklist/)).toBeInTheDocument();
    rerender(<EmergencyCard emergency={{ ...emergency, instant: false }} />);
    expect(screen.queryByText(/emergency checklist/)).not.toBeInTheDocument();
  });
});

describe('ActionStrip', () => {
  test('ActionStrip uses the urgent tone class for URGENT_CONTACT_ACTION', () => {
    const { rerender } = render(<ActionStrip action={ACTIONS.urgent} />);
    expect(screen.getByText(ACTIONS.urgent).closest('.action-strip')).toHaveClass('tone-urgent');
    rerender(<ActionStrip action={ACTIONS.contact} />);
    expect(screen.getByText(ACTIONS.contact).closest('.action-strip')).toHaveClass('tone-contact');
  });
});
