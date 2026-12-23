import type { TestStatus } from '../lib/types'
import './ResultStrip.css'

/** One tick for each result. A long failed tick stands out in a row of short passed ones. */
export function ResultStrip({ results, label }: { results: TestStatus[]; label: string }) {
  return (
    <span className="strip" role="img" aria-label={label}>
      {results.map((status, index) => (
        // The order never changes, so the position is a good key.
        // oxlint-disable-next-line react/no-array-index-key
        <i key={index} className={`tick tick-${status}`} />
      ))}
    </span>
  )
}
