import type {
  Config,
  ConfirmedCause,
  EvaluationReport,
  GroupDetail,
  RunDetail,
  RunSummary,
  Stats,
  TriageResult,
  TriageStep,
} from './types'

const KEY = 'faultnote.api-key'

/** The key stays in this tab. Closing the tab forgets it. */
export const keyStore = {
  read(): string | null {
    try {
      return sessionStorage.getItem(KEY)
    } catch {
      return null // some private windows block storage
    }
  },
  write(key: string | null) {
    try {
      if (key) sessionStorage.setItem(KEY, key)
      else sessionStorage.removeItem(KEY)
    } catch {
      // The key still works until the page is reloaded.
    }
  },
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

export async function toApiError(response: Response): Promise<ApiError> {
  const body: unknown = await response.json().catch(() => null)
  const detail = body && typeof body === 'object' && 'detail' in body ? body.detail : null
  return new ApiError(
    response.status,
    typeof detail === 'string' ? detail : `The server answered ${response.status}.`,
  )
}

export class Api {
  constructor(private readonly key: string | null) {}

  headers(): Record<string, string> {
    return { 'content-type': 'application/json', ...(this.key && { 'x-api-key': this.key }) }
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    let response: Response
    try {
      response = await fetch(path, { ...init, headers: this.headers() })
    } catch {
      throw new ApiError(0, 'The server cannot be reached. Check your connection and try again.')
    }
    if (!response.ok) throw await toApiError(response)
    return (response.status === 204 ? undefined : await response.json()) as T
  }

  config = () => this.request<Config>('/v1/config')
  runs = () => this.request<RunSummary[]>('/v1/runs')
  run = (id: number) => this.request<RunDetail>(`/v1/runs/${id}`)
  group = (id: number) => this.request<GroupDetail>(`/v1/groups/${id}`)
  triage = (id: number) => this.request<TriageResult & { steps: TriageStep[] }>(`/v1/triages/${id}`)
  stats = () => this.request<Stats>('/v1/stats')
  evaluation = () => this.request<EvaluationReport>('/v1/evaluation')

  startTriage = (groupId: number) =>
    this.request<{ triage_id: number }>(`/v1/groups/${groupId}/triages`, { method: 'POST' })

  confirm = (groupId: number, cause: ConfirmedCause, note: string) =>
    this.request<undefined>(`/v1/groups/${groupId}/confirmed-cause`, {
      method: 'PUT',
      body: JSON.stringify({ cause, note }),
    })

  upload = (report: string) =>
    this.request<{ run_id: number; created: boolean }>('/v1/runs', { method: 'POST', body: report })
}
