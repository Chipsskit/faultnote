import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from './api'
import { parseEvent, readEvents } from './sse'

afterEach(() => vi.unstubAllGlobals())

function respond(...pieces: string[]) {
  const encoder = new TextEncoder()
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const piece of pieces) controller.enqueue(encoder.encode(piece))
      controller.close()
    },
  })
  vi.stubGlobal('fetch', () => Promise.resolve(new Response(body)))
}

async function collect() {
  const events = []
  for await (const event of readEvents('/events', {})) events.push(event)
  return events
}

describe('readEvents', () => {
  it('puts events together that arrive in pieces', async () => {
    respond('event: te', 'xt\ndata: "Wa', 'it"\n\nevent: done\ndata: {}\n', '\n')
    expect(await collect()).toEqual([
      { name: 'text', data: 'Wait' },
      { name: 'done', data: {} },
    ])
  })

  it('drops an event that never ended', async () => {
    respond('event: text\ndata: "a"\n\nevent: text\ndata: "b')
    expect(await collect()).toEqual([{ name: 'text', data: 'a' }])
  })

  it('turns a refusal into an error with the reason', async () => {
    vi.stubGlobal('fetch', () =>
      Promise.resolve(Response.json({ detail: 'Try again tomorrow.' }, { status: 429 })),
    )
    await expect(collect()).rejects.toEqual(new ApiError(429, 'Try again tomorrow.'))
  })
})

describe('parseEvent', () => {
  it('ignores comments that only keep the connection open', () => {
    expect(parseEvent(': ping')).toBeNull()
  })
})
