import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { HowItWorks } from '@/features/upload/HowItWorks'
import { renderWithProviders } from '@/test/renderWithProviders'

describe('HowItWorks', () => {
  it('explains the three steps, the columns and triggers Try with sample data', async () => {
    const onTrySample = vi.fn()

    renderWithProviders(<HowItWorks onTrySample={onTrySample} />)
    expect(screen.getByText('Upload reviews')).toBeInTheDocument()
    expect(screen.getByText('Review analysis')).toBeInTheDocument()
    expect(screen.getByText('Replies & approvals')).toBeInTheDocument()
    expect(screen.getByText('Step 1 · Analyze')).toBeInTheDocument()
    expect(screen.getByText('Sentiment & Attribute Agent')).toBeInTheDocument()
    expect(screen.getByText('Step 2 · Respond')).toBeInTheDocument()
    expect(screen.getByText('Response Intelligence Agent')).toBeInTheDocument()
    expect(screen.getByText(/Review ID, Business Name, Brand Name/)).toBeInTheDocument()

    await userEvent.setup().click(
      screen.getByRole('button', { name: /Try with sample data/ }),
    )
    expect(onTrySample).toHaveBeenCalledTimes(1)
  })

  it('shows Preparing demo... and disables the button while loading, and displays sampleError', () => {
    renderWithProviders(
      <HowItWorks
        onTrySample={vi.fn()}
        isTryingSample
        sampleError="Sample analysis failed"
      />,
    )

    const button = screen.getByRole('button', { name: /Preparing demo/ })
    expect(button).toBeDisabled()
    expect(button).toHaveAttribute('aria-busy', 'true')
    expect(screen.getByRole('alert')).toHaveTextContent('Sample analysis failed')
  })
})
