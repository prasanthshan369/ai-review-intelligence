import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it } from 'vitest'
import { ThemeToggle } from '@/app/layout/ThemeToggle'
import { renderWithProviders } from '@/test/renderWithProviders'

describe('ThemeProvider', () => {
  afterEach(() => {
    localStorage.clear()
    document.documentElement.classList.remove('dark')
  })

  it('defaults to dark and offers only Light and Dark themes', () => {
    renderWithProviders(<ThemeToggle />)

    expect(document.documentElement.classList.contains('dark')).toBe(true)
    expect(screen.getByRole('button', { name: 'Dark theme' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    expect(screen.getByRole('group', { name: 'Theme' }).children).toHaveLength(2)
    expect(screen.queryByRole('button', { name: 'System theme' })).not.toBeInTheDocument()
  })

  it('persists Light Mode and restores it on a later mount', async () => {
    const user = userEvent.setup()
    const firstVisit = renderWithProviders(<ThemeToggle />)

    expect(document.documentElement.classList.contains('dark')).toBe(true)

    await user.click(screen.getByRole('button', { name: 'Light theme' }))

    expect(document.documentElement.classList.contains('dark')).toBe(false)
    expect(localStorage.getItem('theme')).toBe('light')

    firstVisit.unmount()
    renderWithProviders(<ThemeToggle />)

    expect(document.documentElement.classList.contains('dark')).toBe(false)
    expect(screen.getByRole('button', { name: 'Light theme' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
  })

  it('persists Dark Mode and restores it on a later mount', async () => {
    localStorage.setItem('theme', 'light')
    const user = userEvent.setup()
    const firstVisit = renderWithProviders(<ThemeToggle />)

    await user.click(screen.getByRole('button', { name: 'Dark theme' }))

    expect(document.documentElement.classList.contains('dark')).toBe(true)
    expect(localStorage.getItem('theme')).toBe('dark')

    firstVisit.unmount()
    renderWithProviders(<ThemeToggle />)

    expect(document.documentElement.classList.contains('dark')).toBe(true)
    expect(screen.getByRole('button', { name: 'Dark theme' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
  })
})
