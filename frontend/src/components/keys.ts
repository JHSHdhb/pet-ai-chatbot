import type { KeyboardEvent } from 'react';

// Enter sends, Shift+Enter adds a line, and Enter that confirms an IME
// composition (e.g. Chinese or Japanese input) never sends.
export function sendOnEnter(event: KeyboardEvent<HTMLTextAreaElement>, canSend: boolean, onSend: () => void) {
  if (event.key !== 'Enter' || event.shiftKey) return;
  if (event.nativeEvent.isComposing || event.keyCode === 229) return;
  event.preventDefault();
  if (canSend) onSend();
}
