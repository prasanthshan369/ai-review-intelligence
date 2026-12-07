import { apiClient, request } from '@/shared/api/client'
import type { HealthResponse } from '@/shared/api/types'

export function getHealth(): Promise<HealthResponse> {
  return request(async () => {
    const { data } = await apiClient.get<HealthResponse>('/health')
    return data
  })
}
