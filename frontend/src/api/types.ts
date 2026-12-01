// Mirrors backend/schemas.py. The server owns actions, sources, and request IDs.
export type Species = 'cat' | 'dog' | 'other';
export type Route = 'emergency_now' | 'contact_vet' | 'ask_followup';

export interface Source {
  id: string;
  title: string;
  url: string;
}

export interface HistoryMessage {
  role: 'user' | 'assistant';
  content: string;
}

export interface ChatRequest {
  species: Species;
  message: string;
  history: HistoryMessage[];
}

export interface ChatResponse {
  route: Route;
  next_action: string;
  reason: string;
  question: string | null;
  source_ids: string[];
  sources: Source[];
  request_id: string;
}

export interface StreamAction {
  request_id: string;
  next_action: string;
  source_ids: string[];
  sources: Source[];
}

export interface StreamStatus {
  request_id: string;
  stage: 'retrieving' | 'generating';
}

export interface StreamError extends ChatResponse {
  error_type: string;
}

export type StreamEvent =
  | { type: 'section'; data: StreamAction }
  | { type: 'status'; data: StreamStatus }
  | { type: 'final'; data: ChatResponse }
  | { type: 'error'; data: StreamError };
