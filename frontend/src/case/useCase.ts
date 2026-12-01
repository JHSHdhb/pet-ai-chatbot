// Wires streamChat into the case reducer: one active request at a time,
// Stop via AbortController, and a generation counter so a cancelled
// request can never write into a newer case.
import { useCallback, useEffect, useReducer, useRef } from 'react';
import { streamChat } from '../api/stream';
import type { Species } from '../api/types';
import { buildRequest, canSend, caseReducer, initialState, type CaseAction, type CaseState } from './reducer';

export interface CaseController {
  state: CaseState;
  selectSpecies(species: Species): void;
  editDraft(text: string): void;
  send(): void;
  stop(): void;
  reset(): void;
}

export function useCase(fetchImpl?: typeof fetch): CaseController {
  const [state, render] = useReducer(caseReducer, initialState);
  // The ref is the synchronous source of truth, so two sends in one tick see the first.
  const stateRef = useRef(state);
  const controllerRef = useRef<AbortController | null>(null);
  const generationRef = useRef(0);

  const dispatch = useCallback((action: CaseAction) => {
    stateRef.current = caseReducer(stateRef.current, action);
    render(action);
  }, []);

  const send = useCallback(() => {
    if (!canSend(stateRef.current)) return;
    dispatch({ type: 'send' });
    const request = buildRequest(stateRef.current);
    const controller = new AbortController();
    const generation = ++generationRef.current;
    const live = () => generationRef.current === generation;
    controllerRef.current = controller;

    void streamChat(request, {
      signal: controller.signal,
      fetchImpl,
      onEvent: (event) => {
        if (live()) dispatch({ type: 'event', event });
      },
    }).then((outcome) => {
      if (!live()) return;
      controllerRef.current = null;
      if (outcome === 'interrupted' || outcome === 'network') dispatch({ type: 'ended', outcome });
      else if (outcome === 'invalid') dispatch({ type: 'invalid' });
      else if (outcome === 'aborted') dispatch({ type: 'stopped' });
    });
  }, [dispatch, fetchImpl]);

  const stop = useCallback(() => controllerRef.current?.abort(), []);

  const reset = useCallback(() => {
    generationRef.current++;
    controllerRef.current?.abort();
    controllerRef.current = null;
    dispatch({ type: 'reset' });
  }, [dispatch]);

  const selectSpecies = useCallback((species: Species) => dispatch({ type: 'selectSpecies', species }), [dispatch]);
  const editDraft = useCallback((text: string) => dispatch({ type: 'editDraft', text }), [dispatch]);

  useEffect(
    () => () => {
      generationRef.current++;
      controllerRef.current?.abort();
    },
    [],
  );

  return { state, selectSpecies, editDraft, send, stop, reset };
}
