// Incremental Server-Sent Events parser. One network read can hold part of a
// frame or several frames, so text is buffered until a blank line ends a frame.

export interface SseFrame {
  event: string;
  data: string;
  id: string | null;
}

export function createSseParser(): { push(text: string): SseFrame[] } {
  let buffer = '';
  let skipLF = false;

  function parseBlock(block: string): SseFrame | null {
    let event = 'message';
    let id: string | null = null;
    const data: string[] = [];
    for (const line of block.split('\n')) {
      if (line === '' || line.startsWith(':')) continue;
      const colon = line.indexOf(':');
      const field = colon === -1 ? line : line.slice(0, colon);
      let value = colon === -1 ? '' : line.slice(colon + 1);
      if (value.startsWith(' ')) value = value.slice(1);
      if (field === 'event') event = value;
      else if (field === 'data') data.push(value);
      else if (field === 'id') id = value;
    }
    return data.length ? { event, data: data.join('\n'), id } : null;
  }

  return {
    push(text: string): SseFrame[] {
      if (!text) return [];
      // A read ending in CR may be the first half of a CRLF split across reads.
      const chunk = skipLF && text.startsWith('\n') ? text.slice(1) : text;
      skipLF = text.endsWith('\r');
      buffer += chunk.replace(/\r\n?/g, '\n');

      const frames: SseFrame[] = [];
      let end = buffer.indexOf('\n\n');
      while (end !== -1) {
        const frame = parseBlock(buffer.slice(0, end));
        if (frame) frames.push(frame);
        buffer = buffer.slice(end + 2);
        end = buffer.indexOf('\n\n');
      }
      return frames;
    },
  };
}
