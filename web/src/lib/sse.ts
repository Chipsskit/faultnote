import { toApiError } from './api'

export interface ServerEvent {
  name: string
  data: unknown
}

/**
 * Reads server-sent events from a fetch response. The browser's own EventSource cannot send a header,
 * and the API key belongs in a header, not in the address.
 */
export async function* readEvents(url: string, init: RequestInit): AsyncGenerator<ServerEvent> {
  const response = await fetch(url, init)
  if (!response.ok) throw await toApiError(response)
  if (!response.body) return

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) return
      buffer += value
      // A piece from the network can end anywhere, so only complete events leave the buffer.
      let end: number
      while ((end = buffer.indexOf('\n\n')) !== -1) {
        const event = parseEvent(buffer.slice(0, end))
        buffer = buffer.slice(end + 2)
        if (event) yield event
      }
    }
  } finally {
    await reader.cancel().catch(() => undefined)
  }
}

export function parseEvent(text: string): ServerEvent | null {
  let name = 'message'
  const data: string[] = []
  for (const line of text.split('\n')) {
    if (line.startsWith('event:')) name = line.slice(6).trim()
    if (line.startsWith('data:')) data.push(line.slice(5).trimStart())
  }
  return data.length ? { name, data: JSON.parse(data.join('\n')) } : null
}
