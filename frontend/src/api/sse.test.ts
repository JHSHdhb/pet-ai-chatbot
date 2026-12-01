import { describe, expect, test } from 'vitest';
import { createSseParser } from './sse';

describe('createSseParser', () => {
  test('parses one complete frame', () => {
    expect(createSseParser().push('id: r:1\nevent: section\ndata: {"a":1}\n\n')).toEqual([
      { id: 'r:1', event: 'section', data: '{"a":1}' },
    ]);
  });

  test('buffers a frame split across pushes', () => {
    const parser = createSseParser();
    expect(parser.push('id: r:1\nev')).toEqual([]);
    expect(parser.push('ent: final\ndata: {}\n')).toEqual([]);
    expect(parser.push('\n')).toEqual([{ id: 'r:1', event: 'final', data: '{}' }]);
  });

  test('returns several frames from one push', () => {
    const frames = createSseParser().push(
      'event: section\ndata: 1\n\nevent: status\ndata: 2\n\n',
    );
    expect(frames.map((f) => [f.event, f.data])).toEqual([
      ['section', '1'],
      ['status', '2'],
    ]);
  });

  test('accepts CRLF and lone CR line endings', () => {
    const parser = createSseParser();
    expect(parser.push('event: a\r\ndata: 1\r\n\r\nevent: b\rdata: 2\r')).toEqual([
      { id: null, event: 'a', data: '1' },
    ]);
    expect(parser.push('\r')).toEqual([{ id: null, event: 'b', data: '2' }]);
  });

  test('treats a CRLF split across pushes as one line break', () => {
    const parser = createSseParser();
    expect(parser.push('event: a\r\ndata: 1\r')).toEqual([]);
    expect(parser.push('\n\r\n')).toEqual([{ id: null, event: 'a', data: '1' }]);
  });

  test('ignores comment-only keep-alive frames', () => {
    expect(createSseParser().push(': keep-alive\n\n')).toEqual([]);
  });

  test('joins multiple data lines with \\n', () => {
    expect(createSseParser().push('data: one\ndata: two\n\n')[0].data).toBe('one\ntwo');
  });

  test('defaults event to "message" and id to null', () => {
    expect(createSseParser().push('data: x\n\n')).toEqual([{ id: null, event: 'message', data: 'x' }]);
  });

  test('drops a trailing incomplete frame (nothing returned without a blank line)', () => {
    expect(createSseParser().push('event: final\ndata: {}\n')).toEqual([]);
  });

  test('strips one leading space after the colon only', () => {
    expect(createSseParser().push('data:  x\n\n')[0].data).toBe(' x');
    expect(createSseParser().push('data:x\n\n')[0].data).toBe('x');
  });
});
