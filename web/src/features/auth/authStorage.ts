const AUTH_STORAGE_KEY = 'demo_auth_session'

interface StoredAuthSession {
  accessToken: string
  expiresAt: string
}

export function readValidToken(): string | null {
  try {
    const raw = localStorage.getItem(AUTH_STORAGE_KEY)
    if (!raw) {
      return null
    }
    const parsed = JSON.parse(raw) as Partial<StoredAuthSession>
    if (typeof parsed.accessToken !== 'string' || !parsed.accessToken.trim()) {
      localStorage.removeItem(AUTH_STORAGE_KEY)
      return null
    }
    const expiresMs = typeof parsed.expiresAt === 'string' ? Date.parse(parsed.expiresAt) : Number.NaN
    if (!Number.isFinite(expiresMs) || Date.now() >= expiresMs) {
      localStorage.removeItem(AUTH_STORAGE_KEY)
      return null
    }
    return parsed.accessToken
  } catch {
    return null
  }
}

export function saveToken(accessToken: string, expiresAt: string): void {
  try {
    const payload: StoredAuthSession = { accessToken, expiresAt }
    localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(payload))
  } catch {
    // Ignore storage errors in restricted browser contexts.
  }
}

export function clearToken(): void {
  try {
    localStorage.removeItem(AUTH_STORAGE_KEY)
  } catch {
    // Ignore storage errors in restricted browser contexts.
  }
}
