import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { AuthContext } from '@/features/auth/AuthContext'
import { clearToken, readValidToken, saveToken } from '@/features/auth/authStorage'
import { onUnauthorized } from '@/shared/api/client'

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [isAuthenticated, setIsAuthenticated] = useState<boolean>(() => Boolean(readValidToken()))
  const [sessionMessage, setSessionMessage] = useState<string | null>(null)

  const clearSession = useCallback(
    (message: string | null) => {
      clearToken()
      queryClient.clear()
      setIsAuthenticated(false)
      setSessionMessage(message)
    },
    [queryClient],
  )

  useEffect(() => {
    return onUnauthorized(() => {
      clearSession('Your 7-day demo session expired or is invalid. Please enter the passcode again.')
    })
  }, [clearSession])

  const login = useCallback((accessToken: string, expiresAt: string) => {
    saveToken(accessToken, expiresAt)
    setSessionMessage(null)
    setIsAuthenticated(true)
  }, [])

  const logout = useCallback(() => {
    clearSession(null)
  }, [clearSession])

  return (
    <AuthContext.Provider value={{ isAuthenticated, sessionMessage, login, logout }}>
      {children}
    </AuthContext.Provider>
  )
}
