import axios from 'axios'
import { clearToken, readValidToken } from '@/features/auth/authStorage'
import { toApiError } from '@/shared/api/errors'

type UnauthorizedListener = () => void
const unauthorizedListeners = new Set<UnauthorizedListener>()

export function onUnauthorized(listener: UnauthorizedListener): () => void {
  unauthorizedListeners.add(listener)
  return () => {
    unauthorizedListeners.delete(listener)
  }
}

export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? '/api',
  timeout: 60_000,
})

apiClient.interceptors.request.use((config) => {
  const token = readValidToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

apiClient.interceptors.response.use(
  (response) => response,
  (err: unknown) => {
    if (axios.isAxiosError(err) && err.response?.status === 401) {
      const url = err.config?.url ?? ''
      if (!url.endsWith('/auth/verify')) {
        clearToken()
        for (const listener of unauthorizedListeners) {
          listener()
        }
      }
    }
    return Promise.reject(err)
  },
)

export async function request<T>(fn: () => Promise<T>): Promise<T> {
  try {
    return await fn()
  } catch (err) {
    throw await toApiError(err)
  }
}
