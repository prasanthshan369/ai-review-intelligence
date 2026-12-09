import { fireEvent, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { BrandSettingsPage } from '@/features/brands/BrandSettingsPage'
import { BrandVoiceForm } from '@/features/brands/BrandVoiceForm'
import * as responsesApi from '@/shared/api/responses'
import { renderWithProviders } from '@/test/renderWithProviders'

vi.mock('@/shared/api/responses', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/shared/api/responses')>()
  return {
    ...actual,
    getBrandVoice: vi.fn(),
    saveBrandVoice: vi.fn(),
  }
})

describe('BrandVoiceForm', () => {
  afterEach(() => {
    vi.resetAllMocks()
  })

  it('shows a short hint instead of the form when brandName is empty', () => {
    renderWithProviders(<BrandVoiceForm brandName="   " />)

    expect(
      screen.getByText('Enter a brand name above to view or customize its reply voice.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Save Brand Voice/ })).not.toBeInTheDocument()
    expect(responsesApi.getBrandVoice).not.toHaveBeenCalled()
  })

  it('does not prefill brand name on BrandSettingsPage and shows hint when empty', async () => {
    const user = userEvent.setup()
    renderWithProviders(<BrandSettingsPage />)

    const brandInput = screen.getByLabelText('Brand name')
    expect(brandInput).toHaveValue('')
    expect(brandInput).toHaveAttribute('placeholder', 'e.g. Spice Garden')

    await user.click(screen.getByRole('tab', { name: /Brand Voice & Replies/i }))
    expect(
      screen.getByText('Enter a brand name above to view or customize its reply voice.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Save Brand Voice/ })).not.toBeInTheDocument()
  })

  it('shows default voice when no custom voice exists (404) and saves updates', async () => {
    const user = userEvent.setup()
    vi.mocked(responsesApi.getBrandVoice).mockRejectedValue({
      status: 404,
      message: 'No brand voice configured',
    })
    vi.mocked(responsesApi.saveBrandVoice).mockResolvedValue({
      brand_name: 'Spice Garden',
      tone: 'friendly and concise',
      communication_guidelines: 'Thank guests by dish.',
      response_templates: ['Glad you enjoyed it!'],
      preferred_vocabulary: ['hospitality'],
      avoid_phrases: ['valued feedback'],
      preferred_language: 'English',
      similarity_threshold: 0.8,
      auto_approve_positive: true,
    })

    renderWithProviders(<BrandVoiceForm brandName="Spice Garden" />)

    expect(await screen.findByText('Default voice')).toBeInTheDocument()
    const toneInput = screen.getByLabelText('Tone')
    expect(toneInput).toHaveValue('warm and professional')

    fireEvent.change(toneInput, { target: { value: 'friendly and concise' } })
    fireEvent.change(screen.getByLabelText('Preferred language (optional)'), {
      target: { value: 'English' },
    })
    fireEvent.change(screen.getByLabelText('Similarity threshold (0–1)'), {
      target: { value: '0.8' },
    })
    fireEvent.change(screen.getByLabelText('Communication guidelines (optional)'), {
      target: { value: 'Thank guests by dish.' },
    })
    fireEvent.change(screen.getByLabelText('Style templates (one per line, optional)'), {
      target: { value: 'Glad you enjoyed it!' },
    })
    fireEvent.change(screen.getByLabelText('Preferred vocabulary (comma-separated)'), {
      target: { value: 'hospitality' },
    })
    fireEvent.change(screen.getByLabelText('Avoid phrases (comma-separated)'), {
      target: { value: 'valued feedback' },
    })
    await user.click(screen.getByRole('checkbox'))

    await user.click(screen.getByRole('button', { name: /Save Brand Voice/ }))

    await waitFor(() =>
      expect(responsesApi.saveBrandVoice).toHaveBeenCalledWith(
        {
          brand_name: 'Spice Garden',
          tone: 'friendly and concise',
          communication_guidelines: 'Thank guests by dish.',
          response_templates: ['Glad you enjoyed it!'],
          preferred_vocabulary: ['hospitality'],
          avoid_phrases: ['valued feedback'],
          preferred_language: 'English',
          similarity_threshold: 0.8,
          auto_approve_positive: true,
        },
        expect.anything(),
      ),
    )
    expect(await screen.findByText(/Saved brand voice for Spice Garden/)).toBeInTheDocument()
  })
})


describe('BrandSettingsPage attributes tab', () => {
  it('shows only a short hint (no forms) until a brand name is entered', () => {
    renderWithProviders(<BrandSettingsPage />)

    expect(
      screen.getByText('Enter a brand name above to view default and custom attributes.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Add Custom Attribute' })).not.toBeInTheDocument()
  })
})
