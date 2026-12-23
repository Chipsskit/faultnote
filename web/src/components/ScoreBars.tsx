import { percent } from '../lib/format'
import type { TriageScore } from '../lib/types'
import './ScoreBars.css'

const PARTS = [
  { key: 'correct', label: 'Right cause' },
  { key: 'asked', label: 'Asked a person' },
  { key: 'wrong', label: 'Wrong cause' },
] as const

/** One bar for each method, always 100% wide: right, handed to a person, wrong. */
export function ScoreBars({ rows, caption }: { rows: TriageScore[]; caption: string }) {
  return (
    <figure className="scores">
      <figcaption>{caption}</figcaption>
      <ul className="legend" aria-hidden="true">
        {PARTS.map((part) => (
          <li key={part.key}>
            <i className={`fill-${part.key}`} /> {part.label}
          </li>
        ))}
      </ul>
      <table>
        <thead>
          <tr>
            <th scope="col">Method</th>
            <th scope="col" className="bar-head">
              <span className="visually-hidden">Bar</span>
            </th>
            {PARTS.map((part) => (
              <th key={part.key} scope="col" className="number">
                {part.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={`${row.method}-${row.model ?? ''}`}>
              <th scope="row">
                {row.label}
                {row.model && <small>{row.model}</small>}
              </th>
              <td className="bar-cell">
                <span
                  className="bar"
                  title={PARTS.map((part) => `${part.label}: ${percent(row[part.key])}`).join('\n')}
                >
                  {PARTS.map(
                    (part) =>
                      row[part.key] > 0 && (
                        <i
                          key={part.key}
                          className={`fill-${part.key}`}
                          style={{ flexGrow: row[part.key] }}
                        />
                      ),
                  )}
                </span>
              </td>
              {PARTS.map((part) => (
                <td key={part.key} className="number">
                  {percent(row[part.key])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  )
}
