// Source display helpers and the plain-text summary for "Copy notes for your vet".
import type { Source } from '../api/types';
import type { CaseState } from './reducer';

const SPECIES_LABEL = { cat: 'Cat', dog: 'Dog', other: 'Another animal' } as const;

export function splitSourceTitle(title: string): { name: string; publisher: string | null } {
  const at = title.indexOf(' | ');
  return at === -1 ? { name: title, publisher: null } : { name: title.slice(0, at), publisher: title.slice(at + 3) };
}

export function uniqueSources(sources: Source[]): Source[] {
  const seen = new Set<string>();
  return sources.filter((source) => !seen.has(source.url) && seen.add(source.url));
}

export function buildVetNotes(state: CaseState): string {
  const [first, second] = state.turns;
  const lines: string[] = [];
  if (state.species) lines.push(`Pet: ${SPECIES_LABEL[state.species]}`);
  if (first) lines.push(`What I noticed: ${first.message}`);
  if (first?.result?.question && second) {
    lines.push(`Mallow asked: ${first.result.question}`, `My answer: ${second.message}`);
  }
  const result = [...state.turns].reverse().find((turn) => turn.result)?.result;
  if (result) {
    lines.push(`Next step: ${result.next_action}`, `Why: ${result.reason}`);
    const sources = uniqueSources(result.sources);
    if (sources.length) {
      lines.push('Sources:');
      for (const source of sources) {
        const { name, publisher } = splitSourceTitle(source.title);
        lines.push(`- ${publisher ? `${name} (${publisher})` : name}: ${source.url}`);
      }
    }
  }
  lines.push('From Mallow, a demo. Not veterinary advice.');
  return lines.join('\n');
}
