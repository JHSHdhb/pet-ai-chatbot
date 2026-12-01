import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, test, vi } from 'vitest';
import { PawTrail, ProgressPill } from './Progress';

const step = (name: string) => screen.getByText(name).closest('li')!;

test('PawTrail marks reached stages done, the latest one current, and Stop calls onStop', async () => {
  const onStop = vi.fn();
  render(<PawTrail stages={['action', 'retrieving']} onStop={onStop} />);
  expect(step('Next step ready')).toHaveClass('is-done');
  expect(step('Reading vet notes')).toHaveAttribute('aria-current', 'step');
  expect(step('Writing your answer')).toHaveClass('is-todo');
  await userEvent.click(screen.getByRole('button', { name: 'Stop' }));
  expect(onStop).toHaveBeenCalledTimes(1);
});

test('PawTrail shows nothing as current before progress arrives', () => {
  render(<PawTrail stages={['action']} onStop={() => {}} />);
  expect(step('Next step ready')).toHaveClass('is-done');
  expect(step('Reading vet notes')).toHaveClass('is-todo');
  expect(screen.queryByRole('listitem', { current: 'step' })).toBeNull();
});

test('PawTrail marks generating current after retrieving is done', () => {
  render(<PawTrail stages={['action', 'retrieving', 'generating']} onStop={() => {}} />);
  expect(step('Reading vet notes')).toHaveClass('is-done');
  expect(step('Writing your answer')).toHaveAttribute('aria-current', 'step');
});

test('ProgressPill pluralizes and falls back to "Checked the answer"', () => {
  const { rerender } = render(<ProgressPill sourceCount={2} />);
  expect(screen.getByText('Read 2 vet notes and checked the answer')).toBeInTheDocument();
  rerender(<ProgressPill sourceCount={1} />);
  expect(screen.getByText('Read 1 vet note and checked the answer')).toBeInTheDocument();
  rerender(<ProgressPill sourceCount={0} />);
  expect(screen.getByText('Checked the answer')).toBeInTheDocument();
});
