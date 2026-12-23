import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { Navigate, NavLink, Outlet, Route, Routes, useLocation } from 'react-router'
import { Problem } from './components/Status'
import { Api, ApiError, keyStore } from './lib/api'
import { SessionContext, useSession } from './lib/useApi'
import { ConnectPage } from './pages/ConnectPage'
import { DocsPage } from './pages/DocsPage'
import { FailurePage } from './pages/FailurePage'
import { QualityPage } from './pages/QualityPage'
import { RunPage } from './pages/RunPage'
import { RunsPage } from './pages/RunsPage'

export function App() {
  const queries = useQueryClient()
  const [key, setKey] = useState(keyStore.read)
  const api = useMemo(() => new Api(key), [key])
  const config = useQuery({ queryKey: ['config'], queryFn: api.config, staleTime: Infinity })
  // Any answer tells us whether the stored key still works.
  const access = useQuery({ queryKey: ['stats'], queryFn: api.stats, enabled: key !== null, retry: false })
  const refused = access.error instanceof ApiError && access.error.status === 401

  const change = useCallback(
    (next: string | null) => {
      keyStore.write(next)
      queries.removeQueries({ predicate: (query) => query.queryKey[0] !== 'config' })
      setKey(next)
    },
    [queries],
  )
  const demoKey = config.data?.demo_key ?? null
  const session = useMemo(
    () => ({ api, isDemo: key !== null && key === demoKey, signOut: () => change(null) }),
    [api, key, demoKey, change],
  )

  if (config.error) {
    return (
      <main className="page">
        <Problem error={config.error} retry={() => void config.refetch()} />
      </main>
    )
  }
  if (!config.data) return null
  if (key === null || refused) return <ConnectPage demoKey={demoKey} onConnect={change} />

  return (
    <SessionContext value={session}>
      <Routes>
        <Route element={<Shell model={config.data.model} />}>
          <Route path="/runs" element={<RunsPage />} />
          <Route path="/runs/:runId" element={<RunPage />} />
          <Route path="/failures/:groupId" element={<FailurePage />} />
          <Route path="/docs" element={<DocsPage />} />
          <Route path="/quality" element={<QualityPage />} />
          <Route path="*" element={<Navigate to="/runs" replace />} />
        </Route>
      </Routes>
    </SessionContext>
  )
}

function Shell({ model }: { model: string | null }) {
  const { isDemo, signOut } = useSession()
  const { pathname } = useLocation()

  // A single-page app has to do what a page load does: start at the top.
  useEffect(() => {
    // The braces matter. New browsers return a promise here, and React would take it for a cleanup function.
    window.scrollTo(0, 0)
  }, [pathname])

  return (
    <>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <header className="shell">
        <NavLink to="/runs" className="wordmark">
          <mark>FaultNote</mark>
        </NavLink>
        <nav aria-label="Main">
          <NavLink to="/runs">Runs</NavLink>
          <NavLink to="/docs">Ask the docs</NavLink>
          <NavLink to="/quality">How often is it right?</NavLink>
        </nav>
        <div className="shell-end">
          <span className="muted">{model ?? 'Rules only, no model'}</span>
          <button type="button" className="quiet" onClick={signOut}>
            {isDemo ? 'Leave the demo' : 'Sign out'}
          </button>
        </div>
      </header>
      <main id="main" className="page" tabIndex={-1}>
        <Outlet />
      </main>
    </>
  )
}
