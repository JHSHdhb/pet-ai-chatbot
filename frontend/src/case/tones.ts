// Urgency tones derive from the server's fixed action strings (backend/triage.py).
import type { Route } from '../api/types';

export const EMERGENCY_ACTION = 'Go to the nearest emergency veterinary hospital now.';
export const URGENT_CONTACT_ACTION = 'Contact an emergency veterinarian now for guidance.';
export const CONTACT_ACTION = 'Contact a veterinarian for guidance on the next step.';

export type Tone = 'emergency' | 'urgent' | 'contact';

export function toneFor(nextAction: string, route?: Route): Tone {
  if (route === 'emergency_now' || nextAction === EMERGENCY_ACTION) return 'emergency';
  if (nextAction === URGENT_CONTACT_ACTION) return 'urgent';
  return 'contact';
}
