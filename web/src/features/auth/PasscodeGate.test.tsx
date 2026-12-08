import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { AppLayout } from '@/app/layout/AppLayout'
import { clearToken, readValidToken, saveToken } from '@/features/auth/authStorage'
import { PasscodeGate } from '@/features/auth/PasscodeGate'
import * as authApi from '@/shared/api/auth'
import { renderWithProviders } from '@/test/renderWithProviders'

vi.mock('@/shared/api/health', () => ({
  getHealth: vi.fn().mockResolvedValue({ status: 'ok', database: 'ok' }),
}))

vi.mock('@/shared/api/auth', () => ({
  verifyPasscode: vi.fn(),
  getAuthSession: vi.fn(),
}))

describe('PasscodeGate & Demo Auth', () => {
  beforeEach(() => {
    clearToken()
    vi.clearAllMocks()
  })

  it('asks for passcode on first visit and unlocks after valid verification', async () => {
    const user = userEvent.setup()
    const futureIso = new Date(Date.now() + 7 * 24 * 60 * 60 * 1000).toISOString()
    vi.mocked(authApi.verifyPasscode).mockResolvedValue({
      access_token: 'jwt-token-123',
      token_type: 'bearer',
      expires_in: 604800,
      expires_at: futureIso,
    })

    renderWithProviders(
      <PasscodeGate>
        <AppLayout />
      </PasscodeGate>,
    )

    expect(screen.getByRole('heading', { name: 'Demo Access' })).toBeInTheDocument()
    await user.type(screen.getByLabelText('Demo passcode'), 'secret-demo-code')
    await user.click(screen.getByRole('button', { name: 'Unlock demo' }))

    await waitFor(() => {
      expect(screen.getByRole('navigation', { name: 'Main navigation' })).toBeInTheDocument()
    })
    expect(readValidToken()).toBe('jwt-token-123')
  })

  it('shows error on invalid passcode and keeps gate locked', async () => {
    const user = userEvent.setup()
    vi.mocked(authApi.verifyPasscode).mockRejectedValue({
      status: 401,
      message: 'Invalid demo passcode',
    })

    renderWithProviders(
      <PasscodeGate>
        <div>Protected Dashboard</div>
      </PasscodeGate>,
    )

    await user.type(screen.getByLabelText('Demo passcode'), 'wrong-code')
    await user.click(screen.getByRole('button', { name: 'Unlock demo' }))

    expect(await screen.findByText('Invalid demo passcode')).toBeInTheDocument()
    expect(screen.queryByText('Protected Dashboard')).not.toBeInTheDocument()
  })

  it('persists valid 7-day token across reload and logs out cleanly', async () => {
    const user = userEvent.setup()
    const futureIso = new Date(Date.now() + 3 * 24 * 60 * 60 * 1000).toISOString()
    saveToken('persisted-jwt', futureIso)

    renderWithProviders(
      <PasscodeGate>
        <AppLayout />
      </PasscodeGate>,
    )

    expect(screen.getByRole('navigation', { name: 'Main navigation' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Log out' }))

    expect(screen.getByRole('heading', { name: 'Demo Access' })).toBeInTheDocument()
    expect(readValidToken()).toBeNull()
  })

  it('asks for passcode again when stored token is expired', () => {
    const pastIso = new Date(Date.now() - 60_000).toISOString()
    saveToken('expired-jwt', pastIso)

    renderWithProviders(
      <PasscodeGate>
        <div>Protected Dashboard</div>
      </PasscodeGate>,
    )

    expect(screen.getByRole('heading', { name: 'Demo Access' })).toBeInTheDocument()
    expect(readValidToken()).toBeNull()
  })
})
