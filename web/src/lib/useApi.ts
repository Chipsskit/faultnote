import { createContext, useContext } from 'react'
import type { Api } from './api'

export interface Session {
  api: Api
  /** True for visitors who use the shared demo key. */
  isDemo: boolean
  signOut: () => void
}

export const SessionContext = createContext<Session | null>(null)

export function useSession(): Session {
  const session = useContext(SessionContext)
  if (!session) throw new Error('useSession needs a SessionContext around it')
  return session
}

export const useApi = () => useSession().api
