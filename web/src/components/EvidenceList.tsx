import { EVIDENCE } from '../lib/causes'
import { markQuotes } from '../lib/quotes'
import type { EvidenceId, GroupDetail, Quote } from '../lib/types'
import './EvidenceList.css'

/* oxlint-disable jsx-a11y/no-noninteractive-tabindex */

const ORDER = Object.keys(EVIDENCE) as EvidenceId[]
const PROSE = new Set<EvidenceId>(['run', 'history', 'similar'])

/** The same evidence the model gets, with the quoted words marked like with a highlighter pen. */
export function EvidenceList({ evidence, quotes }: { evidence: GroupDetail['evidence']; quotes: Quote[] }) {
  const numbered = quotes.map((quote, index) => ({ ...quote, number: index + 1 }))
  // What decided the answer comes first. The rest keeps its order.
  const used = ORDER.filter((id) => quotes.some((quote) => quote.source === id))
  const order = [...used, ...ORDER.filter((id) => !used.includes(id))]
  return (
    <div className="evidence">
      {order.map((id) => {
        const text = evidence[id]
        if (!text) return null
        const segments = markQuotes(
          text,
          numbered.filter((quote) => quote.source === id),
        )
        return (
          <div key={id} className="sheet">
            <h3>{EVIDENCE[id]}</h3>
            {/* Long logs scroll inside their own box. The tabIndex lets a keyboard reach and scroll it. */}
            <div
              className={PROSE.has(id) ? 'prose' : 'log'}
              tabIndex={0}
              role="region"
              aria-label={EVIDENCE[id]}
            >
              {segments.map((segment, index) =>
                segment.quote === null ? (
                  segment.text
                ) : (
                  // oxlint-disable-next-line react/no-array-index-key
                  <mark key={index} id={`quote-${segment.quote}`}>
                    {segment.text}
                  </mark>
                ),
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}
