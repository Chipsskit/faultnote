import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { readEvents } from './sse'
import type { TriageResult, TriageStep } from './types'
import { useApi } from './useApi'

const RECONNECT_MS = 1_500

interface Live {
  triageId: number
  steps: TriageStep[]
  problem: string | null
}

/** The newest explanation of a failure group, and live steps while a new one is being made. */
export function useTriage(groupId: number, newestId: number | null) {
  const api = useApi()
  const queries = useQueryClient()
  const [live, setLive] = useState<Live | null>(null)
  const triageId = live?.triageId ?? newestId

  const stored = useQuery({
    queryKey: ['triage', triageId],
    queryFn: () => api.triage(triageId ?? 0),
    enabled: triageId !== null,
  })
  const state = stored.data?.state
  const working = state === 'queued' || state === 'running'

  // Follow the work while it runs. This also covers a page that was reloaded in the middle.
  useEffect(() => {
    if (!working || triageId === null) return
    const abort = new AbortController()
    const follow = async () => {
      let finished = false
      while (!finished && !abort.signal.aborted) {
        // The server sends all steps again after a reconnect, so the list starts empty each time.
        setLive((now) => ({ triageId, steps: [], problem: now?.problem ?? null }))
        try {
          const url = `/v1/triages/${triageId}/events`
          for await (const event of readEvents(url, { headers: api.headers(), signal: abort.signal })) {
            if (event.name === 'result') finished = true
            if (event.name !== 'step') continue
            const step = event.data as TriageStep
            setLive((now) => now && { ...now, steps: [...now.steps, step], problem: null })
          }
        } catch {
          if (abort.signal.aborted) return
          setLive((now) => now && { ...now, problem: 'The live view broke off. Connecting again…' })
        }
        if (!finished) await new Promise((resolve) => setTimeout(resolve, RECONNECT_MS))
      }
      // The result is in the database now. Everything that shows it has to load it again.
      if (!abort.signal.aborted) await queries.invalidateQueries()
    }
    void follow()
    return () => abort.abort()
  }, [api, queries, triageId, working])

  const start = useMutation({
    mutationFn: () => api.startTriage(groupId),
    onSuccess: ({ triage_id }) => setLive({ triageId: triage_id, steps: [], problem: null }),
  })

  const result: TriageResult | null = stored.data ?? null
  return {
    result,
    steps: working ? (live?.steps ?? []) : (stored.data?.steps ?? []),
    working: working || start.isPending || (live !== null && stored.isPending),
    problem: live?.problem ?? start.error?.message ?? null,
    start: () => start.mutate(),
  }
}
