import { expect, test } from 'vitest';
import { CONTACT_ACTION, EMERGENCY_ACTION, URGENT_CONTACT_ACTION, toneFor } from './tones';
import { ACTIONS } from '../test/fixtures';

test('server action constants match the backend strings exactly', () => {
  expect([EMERGENCY_ACTION, URGENT_CONTACT_ACTION, CONTACT_ACTION]).toEqual([
    ACTIONS.emergency,
    ACTIONS.urgent,
    ACTIONS.contact,
  ]);
});

test('each server action maps to its tone', () => {
  expect(toneFor(ACTIONS.emergency)).toBe('emergency');
  expect(toneFor(ACTIONS.urgent)).toBe('urgent');
  expect(toneFor(ACTIONS.contact)).toBe('contact');
});

test('unknown actions fall back to contact', () => {
  expect(toneFor('Call the clinic.')).toBe('contact');
});

test('route emergency_now is always an emergency', () => {
  expect(toneFor(ACTIONS.contact, 'emergency_now')).toBe('emergency');
});
