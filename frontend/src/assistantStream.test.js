import { describe, expect, it, vi } from 'vitest'
import {
  AssistantEventStreamParser,
  readAssistantEventStream,
} from './assistantStream'

function event(sequence, eventType, payload = {}, conversationId = 12) {
  return {
    event_id: `event-${sequence}`,
    conversation_id: conversationId,
    workflow_id: 'workflow-1',
    sequence,
    event_type: eventType,
    payload,
    timestamp: '2026-12-06T20:00:00+00:00',
  }
}

describe('assistant event stream foundation', () => {
  it('parses fragmented and multiple NDJSON or SSE events safely', () => {
    const observed = []
    const parser = new AssistantEventStreamParser({
      conversationId: 12,
      onEvent: (item) => observed.push(item),
    })

    expect(parser.feed(`data: ${JSON.stringify(event(1, 'status', { stage: 'request_accepted' }))}\n{"eve`)).toHaveLength(1)
    const remainder = parser.feed(`nt_id":"event-2","conversation_id":12,"workflow_id":"workflow-1","sequence":2,"event_type":"completed","payload":{"status":"persisted"},"timestamp":"2026-12-06T20:00:01+00:00"}\n`)
    expect(remainder).toHaveLength(1)
    expect(observed).toHaveLength(2)
    expect(() => parser.finish()).not.toThrow()
  })

  it('rejects malformed, repeated, foreign, oversized, and unsafe events', () => {
    expect(() => new AssistantEventStreamParser({ conversationId: 12 }).feed('{bad}\n')).toThrow(
      'malformed JSON',
    )

    const repeated = new AssistantEventStreamParser({ conversationId: 12 })
    repeated.feed(`${JSON.stringify(event(1, 'status'))}\n`)
    expect(() => repeated.feed(`${JSON.stringify(event(1, 'progress'))}\n`)).toThrow(
      'sequence',
    )

    const foreign = new AssistantEventStreamParser({ conversationId: 12 })
    expect(() => foreign.feed(`${JSON.stringify(event(1, 'status', {}, 99))}\n`)).toThrow(
      'another conversation',
    )

    const unsafe = new AssistantEventStreamParser({ conversationId: 12 })
    expect(() => unsafe.feed(`${JSON.stringify(event(1, 'status', { thinking: 'hidden' }))}\n`)).toThrow(
      'unsafe',
    )

    const oversized = new AssistantEventStreamParser({ conversationId: 12 })
    expect(() => oversized.feed(`${JSON.stringify(event(1, 'status', { message: 'x'.repeat(17000) }))}\n`)).toThrow(
      'event size',
    )
  })

  it('does not expose text_delta and rejects missing or duplicate terminals', () => {
    const observed = vi.fn()
    const parser = new AssistantEventStreamParser({ conversationId: 12, onEvent: observed })
    parser.feed(`${JSON.stringify(event(1, 'text_delta', { message: 'plain text' }))}\n`)
    expect(observed).not.toHaveBeenCalled()
    expect(() => parser.finish()).toThrow('terminal event')

    const completed = new AssistantEventStreamParser({ conversationId: 12 })
    completed.feed(`${JSON.stringify(event(1, 'completed', { status: 'persisted' }))}\n`)
    expect(() => completed.feed(`${JSON.stringify(event(2, 'completed', { status: 'persisted' }))}\n`)).toThrow(
      'already completed',
    )
  })

  it('supports abort and network stream cleanup', async () => {
    const controller = new AbortController()
    controller.abort()
    const response = new Response('data: not-used\n')
    await expect(readAssistantEventStream(response, {
      conversationId: 12,
      signal: controller.signal,
    })).rejects.toMatchObject({ name: 'AbortError' })

    const encoder = new TextEncoder()
    const stream = new ReadableStream({
      start(writer) {
        writer.enqueue(encoder.encode(
          `${JSON.stringify(event(1, 'completed', { status: 'persisted' }))}\n`,
        ))
        writer.close()
      },
    })
    await expect(readAssistantEventStream(new Response(stream), {
      conversationId: 12,
    })).resolves.toBeUndefined()
  })
})
