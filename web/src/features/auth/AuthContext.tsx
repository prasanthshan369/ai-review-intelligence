import { createContext, useContext } from 'react'

export interface AuthContextValue {
  isAuthenticated: boolean
  sessionMessage: string | null
  login: (accessToken: string, expiresAt: string) => void
  logout: () => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider')
  }
  return ctx
}
