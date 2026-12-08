import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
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

    await user.clear(toneInput)
    await user.type(toneInput, 'friendly and concise')
    await user.type(screen.getByLabelText('Preferred language (optional)'), 'English')
    await user.type(screen.getByLabelText('Similarity threshold (0–1)'), '0.8')
    await user.type(
      screen.getByLabelText('Communication guidelines (optional)'),
      'Thank guests by dish.',
    )
    await user.type(
      screen.getByLabelText('Style templates (one per line, optional)'),
      'Glad you enjoyed it!',
    )
    await user.type(screen.getByLabelText('Preferred vocabulary (comma-separated)'), 'hospitality')
    await user.type(screen.getByLabelText('Avoid phrases (comma-separated)'), 'valued feedback')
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

