export interface Segment {
  text: string
  /** The number of the quote this piece belongs to, or null for ordinary text. */
  quote: number | null
}

const SKIPPED = `[\\s"'\`“”‘’…]*`

/**
 * Finds quotes in a piece of evidence and cuts the text around them. It ignores spacing, quote marks and
 * letter case, because the check on the server does too (`backend/src/faultnote/ai/checks.py`).
 */
export function markQuotes(text: string, quotes: { number: number; quote: string }[]): Segment[] {
  const found = quotes
    .flatMap(({ number, quote }) => {
      const pattern = toPattern(quote)
      const match = pattern?.exec(text)
      return match ? [{ number, start: match.index, end: match.index + match[0].length }] : []
    })
    .sort((a, b) => a.start - b.start)

  const segments: Segment[] = []
  let position = 0
  for (const { number, start, end } of found) {
    if (start < position) continue // two quotes overlap: the first one keeps the text
    if (start > position) segments.push({ text: text.slice(position, start), quote: null })
    segments.push({ text: text.slice(start, end), quote: number })
    position = end
  }
  if (position < text.length) segments.push({ text: text.slice(position), quote: null })
  return segments
}

function toPattern(quote: string): RegExp | null {
  const parts = quote.replaceAll('→', '->').match(/[\p{L}\p{N}_]+|[^\p{L}\p{N}_\s"'`“”‘’…]/gu)
  if (!parts) return null
  const escaped = parts.map((part) => part.replace(/[.*+?^${}()|[\]\\/]/g, '\\$&'))
  return new RegExp(escaped.join(SKIPPED), 'iu')
}
