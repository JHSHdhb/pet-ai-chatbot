import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, test, vi } from 'vitest';
import { StartScreen } from './StartScreen';
import type { Notice } from '../case/reducer';
import type { Species } from '../api/types';

function renderStart(overrides: Partial<{ species: Species | null; draft: string; notice: Notice; canSend: boolean }> = {}) {
  const props = {
    species: null,
    draft: '',
    notice: null,
    canSend: false,
    onSpecies: vi.fn(),
    onDraft: vi.fn(),
    onSend: vi.fn(),
    ...overrides,
  };
  render(<StartScreen {...props} />);
  return props;
}

describe('StartScreen', () => {
  test('species cards form a radio group and selecting one calls onSpecies', async () => {
    const props = renderStart({ species: 'cat' });
    expect(screen.getByRole('radiogroup', { name: 'Who are we checking on?' })).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: 'Cat' })).toBeChecked();
    await userEvent.click(screen.getByRole('radio', { name: 'Dog' }));
    expect(props.onSpecies).toHaveBeenCalledWith('dog');
    await userEvent.click(screen.getByRole('radio', { name: 'Another animal' }));
    expect(props.onSpecies).toHaveBeenCalledWith('other');
  });

  test('Start check-in is disabled when canSend is false', () => {
    renderStart({ canSend: false });
    expect(screen.getByRole('button', { name: 'Start check-in' })).toBeDisabled();
  });

  test('Start check-in calls onSend when enabled', async () => {
    const props = renderStart({ species: 'dog', draft: 'Limping', canSend: true });
    await userEvent.click(screen.getByRole('button', { name: 'Start check-in' }));
    expect(props.onSend).toHaveBeenCalledTimes(1);
  });

  test('Enter calls onSend; Shift+Enter does not', () => {
    const props = renderStart({ species: 'dog', draft: 'Limping', canSend: true });
    const box = screen.getByRole('textbox', { name: "What's happening right now?" });
    fireEvent.keyDown(box, { key: 'Enter', shiftKey: true });
    expect(props.onSend).not.toHaveBeenCalled();
    fireEvent.keyDown(box, { key: 'Enter' });
    expect(props.onSend).toHaveBeenCalledTimes(1);
  });

  test('Enter does not send while canSend is false', () => {
    const props = renderStart({ species: null, draft: 'Limping', canSend: false });
    fireEvent.keyDown(screen.getByRole('textbox'), { key: 'Enter' });
    expect(props.onSend).not.toHaveBeenCalled();
  });

  test('Enter during IME composition does not send', () => {
    const props = renderStart({ species: 'cat', draft: '猫', canSend: true });
    fireEvent.keyDown(screen.getByRole('textbox'), { key: 'Enter', isComposing: true });
    fireEvent.keyDown(screen.getByRole('textbox'), { key: 'Enter', keyCode: 229 });
    expect(props.onSend).not.toHaveBeenCalled();
  });

  test('typing calls onDraft', async () => {
    const props = renderStart();
    await userEvent.type(screen.getByRole('textbox'), 'H');
    expect(props.onDraft).toHaveBeenCalledWith('H');
  });

  test('a chip fills the textarea via onDraft and does not send', async () => {
    const props = renderStart({ species: 'dog', canSend: false });
    await userEvent.click(screen.getByRole('button', { name: 'Getting ready for a vet visit' }));
    expect(props.onDraft).toHaveBeenCalledWith('We have a vet visit coming up. What should I bring?');
    expect(props.onSend).not.toHaveBeenCalled();
  });

  test('textarea has maxLength 2000 and an accessible label', () => {
    renderStart();
    expect(screen.getByRole('textbox', { name: "What's happening right now?" })).toHaveAttribute('maxLength', '2000');
  });

  test('stopped notice is shown', () => {
    renderStart({ notice: 'stopped' });
    expect(screen.getByText('Stopped before Mallow finished. Nothing was answered.')).toBeInTheDocument();
  });

  test('invalid notice is shown', () => {
    renderStart({ notice: 'invalid' });
    expect(
      screen.getByText("Mallow couldn't read that message. Keep it under 2,000 characters and try again."),
    ).toBeInTheDocument();
  });
});
