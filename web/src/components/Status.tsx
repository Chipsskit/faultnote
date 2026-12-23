import type { ReactNode } from 'react'

/** Loading, broken and empty all say what is happening and what to do next. */
export function Loading({ what }: { what: string }) {
  return (
    <p className="status" role="status">
      Loading {what}…
    </p>
  )
}

export function Problem({ error, retry }: { error: Error; retry?: () => void }) {
  return (
    <div className="status" role="alert">
      <p>{error.message}</p>
      {retry && (
        <button type="button" onClick={retry}>
          Try again
        </button>
      )}
    </div>
  )
}

export function Empty({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="status">
      <h2>{title}</h2>
      {children}
    </div>
  )
}
