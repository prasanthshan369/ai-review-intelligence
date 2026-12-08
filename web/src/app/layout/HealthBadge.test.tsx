import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { HealthBadge } from '@/app/layout/HealthBadge'
import * as healthApi from '@/shared/api/health'
import { renderWithProviders } from '@/test/renderWithProviders'

vi.mock('@/shared/api/health', () => ({ getHealth: vi.fn() }))

describe('HealthBadge', () => {
  afterEach(() => {
    vi.unstubAllEnvs()
    vi.resetAllMocks()
  })

  it('shows nothing while the API is healthy (default)', async () => {
    vi.mocked(healthApi.getHealth).mockResolvedValue({ status: 'ok', database: 'ok' })
    const { container } = renderWithProviders(<HealthBadge />)
    await waitFor(() => expect(healthApi.getHealth).toHaveBeenCalled())
    await waitFor(() => expect(container).toBeEmptyDOMElement())
  })

  it('shows the green badge only when VITE_SHOW_API_STATUS=true', async () => {
    vi.stubEnv('VITE_SHOW_API_STATUS', 'true')
    vi.mocked(healthApi.getHealth).mockResolvedValue({ status: 'ok', database: 'ok' })
    renderWithProviders(<HealthBadge />)
    expect(await screen.findByText('API ok')).toBeInTheDocument()
  })

  it('shows "Service unavailable" with a retry button when the API is down', async () => {
    vi.mocked(healthApi.getHealth).mockRejectedValue({ message: 'Backend not reachable' })
    renderWithProviders(<HealthBadge />)
    expect(await screen.findByText('Service unavailable')).toBeInTheDocument()
    const retry = screen.getByRole('button', { name: 'Retry connection' })
    vi.mocked(healthApi.getHealth).mockResolvedValue({ status: 'ok', database: 'ok' })
    await userEvent.setup().click(retry)
    await waitFor(() => expect(screen.queryByText('Service unavailable')).toBeNull())
  })

  it('shows "Service degraded" when the database check fails', async () => {
    vi.mocked(healthApi.getHealth).mockResolvedValue({ status: 'ok', database: 'error' })
    renderWithProviders(<HealthBadge />)
    expect(await screen.findByText('Service degraded')).toBeInTheDocument()
  })
})
