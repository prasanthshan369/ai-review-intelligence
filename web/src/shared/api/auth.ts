import { apiClient, request } from '@/shared/api/client'
import type { AuthSessionResponse, PasscodeVerifyRequest, TokenResponse } from '@/shared/api/types'

export function verifyPasscode(passcode: string): Promise<TokenResponse> {
  return request(async () => {
    const payload: PasscodeVerifyRequest = { passcode }
    const { data } = await apiClient.post<TokenResponse>('/auth/verify', payload)
    return data
  })
}

export function getAuthSession(): Promise<AuthSessionResponse> {
  return request(async () => {
    const { data } = await apiClient.get<AuthSessionResponse>('/auth/session')
    return data
  })
}
