import { describe, expect, it } from 'vitest'
import { markQuotes } from './quotes'

const LOG = 'POST /api/orders -> 500 after 14 ms, answer: {"error":"no id"}\nGET /next -> 200'
const marked = (text: string, ...quotes: string[]) =>
  markQuotes(
    text,
    quotes.map((quote, index) => ({ number: index + 1, quote })),
  )
    .filter((segment) => segment.quote !== null)
    .map((segment) => segment.text)

describe('markQuotes', () => {
  it('marks the exact words and keeps the rest', () => {
    expect(markQuotes(LOG, [{ number: 1, quote: '500 after 14 ms' }])).toEqual([
      { text: 'POST /api/orders -> ', quote: null },
      { text: '500 after 14 ms', quote: 1 },
      { text: ', answer: {"error":"no id"}\nGET /next -> 200', quote: null },
    ])
  })

  it('finds what the server accepts: other quote marks, spacing, arrows and case', () => {
    expect(marked(LOG, "ANSWER:  {'error': 'no id'}")).toEqual(['answer: {"error":"no id"}'])
    expect(marked(LOG, 'POST /api/orders → 500')).toEqual(['POST /api/orders -> 500'])
  })

  it('leaves the text alone when a quote is not there', () => {
    expect(markQuotes(LOG, [{ number: 1, quote: 'timeout' }])).toEqual([{ text: LOG, quote: null }])
    expect(marked(LOG, '', '"')).toEqual([])
  })

  it('orders quotes by position and never marks a word twice', () => {
    expect(marked(LOG, 'GET /next', '500 after', 'after 14')).toEqual(['500 after', 'GET /next'])
  })

  it('treats signs as text, not as a pattern', () => {
    expect(marked('Price (₹250) * 2 = [500]?', '(₹250) * 2')).toEqual(['(₹250) * 2'])
  })
})
