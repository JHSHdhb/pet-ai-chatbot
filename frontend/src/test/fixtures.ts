// Payloads shaped like backend/schemas.py, with server strings copied verbatim.
import type { ChatResponse, Source, StreamAction, StreamError, StreamStatus } from '../api/types';

export const REQUEST_ID = 'req-1';

export const ACTIONS = {
  emergency: 'Go to the nearest emergency veterinary hospital now.',
  urgent: 'Contact an emergency veterinarian now for guidance.',
  contact: 'Contact a veterinarian for guidance on the next step.',
} as const;

export const CORNELL: Source = {
  id: 'cornell_urgent_care',
  title: 'Urgent Care | Cornell University Hospital for Animals',
  url: 'https://www.vet.cornell.edu/hospitals/services/urgent-care',
};

export const FDA_MEDS: Source = {
  id: 'prep_medication_list',
  title: 'Veterinary Medication Errors | FDA',
  url: 'https://www.fda.gov/animal-veterinary/product-safety-information/veterinary-medication-errors',
};

export function action(nextAction: string, sources: Source[] = []): StreamAction {
  return { request_id: REQUEST_ID, next_action: nextAction, source_ids: sources.map((s) => s.id), sources };
}

export function status(stage: StreamStatus['stage']): StreamStatus {
  return { request_id: REQUEST_ID, stage };
}

export function final(partial: Partial<ChatResponse> = {}): ChatResponse {
  const sources = partial.sources ?? [];
  return {
    route: 'contact_vet',
    next_action: ACTIONS.contact,
    reason: 'A veterinarian can advise on the next step.',
    question: null,
    source_ids: sources.map((s) => s.id),
    sources,
    request_id: REQUEST_ID,
    ...partial,
  };
}

export function error(partial: Partial<StreamError> = {}): StreamError {
  return {
    ...final({ reason: 'An assessment is unavailable. A veterinarian can advise on the next step.' }),
    error_type: 'provider_timeout',
    ...partial,
  };
}
