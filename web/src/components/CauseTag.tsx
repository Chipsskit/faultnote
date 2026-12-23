import { CAUSES } from '../lib/causes'
import type { Cause } from '../lib/types'
import './CauseTag.css'

// A shape for each cause, so the colour never has to carry the meaning alone.
const SHAPES: Record<Cause, string> = {
  product_bug: 'M2 2h10v10H2z',
  test_bug: 'M7 1.5 13 12.5H1z',
  timing: 'M7 1a6 6 0 1 0 0 12A6 6 0 0 0 7 1Zm-1 2.6h2v3l2.2 1.6-1.1 1.6L6 7.6z',
  environment: 'M7 .8 13.2 7 7 13.2.8 7z',
  needs_human: 'M7 1a6 6 0 1 0 0 12A6 6 0 0 0 7 1Zm0 2.4a3.6 3.6 0 1 1 0 7.2 3.6 3.6 0 0 1 0-7.2Z',
}

export function CauseMark({ cause }: { cause: Cause }) {
  return (
    <svg
      className={`cause-mark cause-${cause}`}
      viewBox="0 0 14 14"
      width="14"
      height="14"
      aria-hidden="true"
    >
      <path d={SHAPES[cause]} fillRule="evenodd" />
    </svg>
  )
}

export function CauseTag({ cause }: { cause: Cause }) {
  return (
    <span className="cause-tag">
      <CauseMark cause={cause} />
      {CAUSES[cause].label}
    </span>
  )
}
