const EVENT_TYPES = new Set([
  'status',
  'progress',
  'tool_started',
  'tool_completed',
  'validation',
  'text_delta',
  'completed',
  'error',
  'cancelled',
])

const TERMINAL_TYPES = new Set(['completed', 'error', 'cancelled'])
const UNSAFE_PAYLOAD_KEYS = new Set([
  'content',
  'text',
  'thinking',
  'raw',
  'tool_arguments',
  'tool_result',
  'model_json',
  'draft',
  'analytics',
])
const SAFE_PAYLOAD_KEYS = new Set([
  'stage',
  'status',
  'code',
  'message',
  'tool',
  'tool_status',
  'validated',
  'completed',
])
const MAX_EVENT_BYTES = 16 * 1024
const MAX_STREAM_BYTES = 1024 * 1024

function byteLength(value) {
  return new TextEncoder().encode(value).length
}

export class AssistantEventStreamParser {
  constructor({ conversationId, onEvent } = {}) {
    this.conversationId = conversationId
    this.onEvent = onEvent
    this.buffer = ''
    this.receivedBytes = 0
    this.expectedSequence = 1
    this.terminalSeen = false
  }

  feed(chunk) {
    if (this.terminalSeen) throw new Error('Assistant event stream already completed.')
    if (typeof chunk !== 'string') throw new Error('Assistant event chunk must be text.')
    this.receivedBytes += byteLength(chunk)
    if (this.receivedBytes > MAX_STREAM_BYTES) {
      throw new Error('Assistant event stream exceeded the output limit.')
    }
    this.buffer += chunk

    const events = []
    while (true) {
      const newlineIndex = this.buffer.indexOf('\n')
      if (newlineIndex < 0) break
      let line = this.buffer.slice(0, newlineIndex).replace(/\r$/, '')
      this.buffer = this.buffer.slice(newlineIndex + 1)
      if (!line) continue
      if (line.startsWith('data:')) line = line.slice(5).trimStart()
      if (!line || line === '[DONE]') continue

      let event
      try {
        event = JSON.parse(line)
      } catch {
        throw new Error('Assistant event stream contained malformed JSON.')
      }
      const validated = this.validate(event)
      events.push(validated)
      if (validated.event_type === 'text_delta') continue
      if (typeof this.onEvent === 'function') this.onEvent(validated)
    }
    return events
  }

  finish() {
    if (this.buffer.trim()) {
      let line = this.buffer.trim()
      if (line.startsWith('data:')) line = line.slice(5).trimStart()
      if (line && line !== '[DONE]') {
        let event
        try {
          event = JSON.parse(line)
        } catch {
          throw new Error('Assistant event stream contained malformed JSON.')
        }
        const validated = this.validate(event)
        if (validated.event_type !== 'text_delta' && typeof this.onEvent === 'function') {
          this.onEvent(validated)
        }
      }
      this.buffer = ''
    }
    if (!this.terminalSeen) throw new Error('Assistant event stream ended without a terminal event.')
  }

  validate(event) {
    if (!event || typeof event !== 'object' || Array.isArray(event)) {
      throw new Error('Assistant event must be an object.')
    }
    const encoded = JSON.stringify(event)
    if (byteLength(encoded) > MAX_EVENT_BYTES) throw new Error('Assistant event exceeded the event size limit.')
    if (!EVENT_TYPES.has(event.event_type)) throw new Error('Assistant event has an unsupported event type.')
    if (!Number.isInteger(event.sequence) || event.sequence <= 0) {
      throw new Error('Assistant event has an invalid sequence number.')
    }
    if (event.sequence !== this.expectedSequence) {
      throw new Error('Assistant event sequence is missing or repeated.')
    }
    if (this.conversationId != null && Number(event.conversation_id) !== Number(this.conversationId)) {
      throw new Error('Assistant event belongs to another conversation.')
    }
    if (!event.payload || typeof event.payload !== 'object' || Array.isArray(event.payload)) {
      throw new Error('Assistant event payload must be an object.')
    }
    if (Object.keys(event.payload).some((key) => UNSAFE_PAYLOAD_KEYS.has(key))) {
      throw new Error('Assistant event payload contains unsafe content.')
    }
    if (!Object.keys(event.payload).every((key) => SAFE_PAYLOAD_KEYS.has(key))) {
      throw new Error('Assistant event payload contains an unknown public field.')
    }
    if (TERMINAL_TYPES.has(event.event_type) && this.terminalSeen) {
      throw new Error('Assistant event stream has duplicate terminal events.')
    }

    this.expectedSequence += 1
    if (TERMINAL_TYPES.has(event.event_type)) this.terminalSeen = true
    return event
  }
}

export async function readAssistantEventStream(response, {
  conversationId,
  signal,
  onEvent,
} = {}) {
  if (!response || !response.body) throw new Error('Assistant event stream is unavailable.')
  const parser = new AssistantEventStreamParser({ conversationId, onEvent })
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  try {
    while (true) {
      if (signal?.aborted) throw new DOMException('The assistant event stream was aborted.', 'AbortError')
      const { done, value } = await reader.read()
      if (done) break
      parser.feed(decoder.decode(value, { stream: true }))
    }
    const remainder = decoder.decode()
    if (remainder) parser.feed(remainder)
    parser.finish()
  } catch (error) {
    if (signal?.aborted) throw new DOMException('The assistant event stream was aborted.', 'AbortError')
    throw error
  } finally {
    reader.releaseLock()
  }
}
