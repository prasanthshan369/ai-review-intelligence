import { fireEvent, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { BrandSettingsPage } from '@/features/brands/BrandSettingsPage'
import { BrandVoiceForm } from '@/features/brands/BrandVoiceForm'
import * as brandsApi from '@/shared/api/brands'
import * as responsesApi from '@/shared/api/responses'
import type { BrandAttributeItem, ResponseItem } from '@/shared/api/types'
import { renderWithProviders } from '@/test/renderWithProviders'

vi.mock('@/shared/api/responses', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/shared/api/responses')>()
  return {
    ...actual,
    getBrandVoice: vi.fn(),
    saveBrandVoice: vi.fn(),
    listResponses: vi.fn(),
  }
})

vi.mock('@/shared/api/brands', () => ({
  createBrandAttribute: vi.fn(),
  listBrandAttributes: vi.fn(),
}))

function responseFor(businessName: string): ResponseItem {
  return { business_name: businessName } as ResponseItem
}

function attribute(overrides: Partial<BrandAttributeItem>): BrandAttributeItem {
  return {
    attribute_id: 'food_quality',
    name: 'Food Quality',
    category: 'Restaurant / Hotel',
    parent_id: null,
    is_custom: false,
    ...overrides,
  } as BrandAttributeItem
}

describe('BrandVoiceForm', () => {
  afterEach(() => {
    vi.resetAllMocks()
  })

  it('shows a short hint instead of the form when brandName is empty', () => {
    renderWithProviders(<BrandVoiceForm brandName="   " />)

    expect(
      screen.getByText('Select or add a brand above to view or customize its reply voice.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Save Brand Voice/ })).not.toBeInTheDocument()
    expect(responsesApi.getBrandVoice).not.toHaveBeenCalled()
  })

  it('shows a compact add-first-brand state when no brands exist', async () => {
    const user = userEvent.setup()
    vi.mocked(responsesApi.listResponses).mockResolvedValue([])
    renderWithProviders(<BrandSettingsPage />)

    const addButton = await screen.findByRole('button', { name: /Add your first brand/ })
    expect(screen.getByLabelText('Brand name')).toHaveValue('')
    expect(screen.queryByText('No brand selected')).not.toBeInTheDocument()

    await user.click(addButton)
    expect(screen.getByLabelText('New brand name')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Add your first brand/ })).not.toBeInTheDocument()
  })

  it('keeps Save disabled until a field changes', async () => {
    vi.mocked(responsesApi.getBrandVoice).mockRejectedValue({ status: 404, message: 'none' })
    renderWithProviders(<BrandVoiceForm brandName="Spice Garden" />)

    const user = userEvent.setup()
    const saveButton = await screen.findByRole('button', { name: /Save Brand Voice/ })
    expect(saveButton).toBeDisabled()
    await user.selectOptions(screen.getByLabelText('Tone'), 'Formal')
    expect(saveButton).toBeEnabled()
    await user.selectOptions(screen.getByLabelText('Tone'), 'warm and professional')
    expect(saveButton).toBeDisabled()
  })

  it('keeps a custom saved threshold, tone and language unchanged on save', async () => {
    const user = userEvent.setup()
    vi.mocked(responsesApi.getBrandVoice).mockResolvedValue({
      brand_name: 'Spice Garden',
      tone: 'playful but respectful',
      communication_guidelines: null,
      response_templates: [],
      preferred_vocabulary: [],
      avoid_phrases: [],
      preferred_language: 'Klingon',
      similarity_threshold: 0.78,
      auto_approve_positive: false,
    })
    vi.mocked(responsesApi.saveBrandVoice).mockImplementation((voice) => Promise.resolve(voice))
    renderWithProviders(<BrandVoiceForm brandName="Spice Garden" />)

    expect(await screen.findByText('Custom (0.78)')).toBeInTheDocument()
    expect(screen.getByLabelText('Custom tone')).toHaveValue('playful but respectful')
    expect(screen.getByLabelText('Other language')).toHaveValue('Klingon')

    await user.click(screen.getByRole('switch'))
    await user.click(screen.getByRole('button', { name: /Save Brand Voice/ }))
    await waitFor(() =>
      expect(responsesApi.saveBrandVoice).toHaveBeenCalledWith(
        expect.objectContaining({
          tone: 'playful but respectful',
          preferred_language: 'Klingon',
          similarity_threshold: 0.78,
          auto_approve_positive: true,
        }),
        expect.anything(),
      ),
    )
  })

  it('adds a guideline suggestion chip to the guidelines box', async () => {
    const user = userEvent.setup()
    vi.mocked(responsesApi.getBrandVoice).mockRejectedValue({ status: 404, message: 'none' })
    renderWithProviders(<BrandVoiceForm brandName="Spice Garden" />)

    await user.click(await screen.findByRole('button', { name: '+ Keep replies under 3 sentences.' }))
    expect(screen.getByLabelText('Communication guidelines (optional)')).toHaveValue(
      'Keep replies under 3 sentences.',
    )
    expect(
      screen.queryByRole('button', { name: '+ Keep replies under 3 sentences.' }),
    ).not.toBeInTheDocument()
  })

  it('shows the similarity hint and an auto-approve switch', async () => {
    const user = userEvent.setup()
    vi.mocked(responsesApi.getBrandVoice).mockRejectedValue({ status: 404, message: 'none' })
    renderWithProviders(<BrandVoiceForm brandName="Spice Garden" />)

    expect(
      await screen.findByText(/Lower = stricter/),
    ).toBeInTheDocument()
    expect(
      screen.getByText('Example only, not AI generated'),
    ).toBeInTheDocument()
    const toggle = screen.getByRole('switch', { name: /Auto-approve routine positive replies/ })
    expect(toggle).toHaveAttribute('aria-checked', 'false')
    await user.click(toggle)
    expect(toggle).toHaveAttribute('aria-checked', 'true')
    expect(
      screen.getByText('Flagged, negative and mixed replies still need human review.'),
    ).toBeInTheDocument()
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
    expect(screen.getByLabelText('Tone')).toHaveValue('warm and professional')

    await user.selectOptions(screen.getByLabelText('Tone'), 'Custom…')
    fireEvent.change(screen.getByLabelText('Custom tone'), {
      target: { value: 'friendly and concise' },
    })
    await user.selectOptions(screen.getByLabelText('Reply language'), 'English')
    fireEvent.change(screen.getByRole('slider'), { target: { value: '0' } })
    fireEvent.change(screen.getByLabelText('Communication guidelines (optional)'), {
      target: { value: 'Thank guests by dish.' },
    })
    fireEvent.change(screen.getByLabelText('Style examples (one per line, optional)'), {
      target: { value: 'Glad you enjoyed it!' },
    })
    await user.type(screen.getByLabelText('Preferred words'), 'hospitality{Enter}')
    await user.type(screen.getByLabelText('Phrases to avoid'), 'valued feedback{Enter}')
    await user.click(screen.getByRole('switch'))
    expect(screen.getByText('Unsaved changes')).toBeInTheDocument()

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
    expect(await screen.findByRole('status')).toHaveTextContent('Saved')
    expect(screen.getByRole('button', { name: /Save Brand Voice/ })).toBeDisabled()
  })
})


describe('BrandSettingsPage attributes tab', () => {
  afterEach(() => {
    vi.resetAllMocks()
  })

  it('lists existing brands plus a new-brand option', async () => {
    vi.mocked(brandsApi.listBrandAttributes).mockResolvedValue([])
    vi.mocked(responsesApi.listResponses).mockResolvedValue([
      responseFor('Spice Garden'),
      responseFor('Blue Bay Cafe'),
      responseFor('Spice Garden'),
    ])
    renderWithProviders(<BrandSettingsPage />)

    expect(await screen.findByRole('option', { name: 'Blue Bay Cafe' })).toBeInTheDocument()
    expect(screen.getAllByRole('option', { name: 'Spice Garden' })).toHaveLength(1)
    expect(screen.getByRole('option', { name: '+ New brand' })).toBeInTheDocument()
  })

  it('opens on the most recently used brand', async () => {
    vi.mocked(brandsApi.listBrandAttributes).mockResolvedValue([])
    vi.mocked(responsesApi.listResponses).mockResolvedValue([
      responseFor('Blue Bay Cafe'),
      responseFor('Spice Garden'),
    ])
    renderWithProviders(<BrandSettingsPage />)

    await waitFor(() => expect(screen.getByLabelText('Brand name')).toHaveValue('Spice Garden'))
    expect(brandsApi.listBrandAttributes).toHaveBeenCalledWith('Spice Garden', undefined)
  })

  it('auto-fills the category for an existing brand and hides the filter', async () => {
    const user = userEvent.setup()
    vi.mocked(responsesApi.listResponses).mockResolvedValue([responseFor('Spice Garden')])
    vi.mocked(brandsApi.listBrandAttributes).mockResolvedValue([
      attribute({}),
      attribute({ attribute_id: 'valet_parking', name: 'Valet Parking', is_custom: true }),
    ])
    renderWithProviders(<BrandSettingsPage />)

    await screen.findByRole('option', { name: 'Spice Garden' })
    await user.selectOptions(screen.getByLabelText('Brand name'), 'Spice Garden')

    expect(await screen.findByText('Restaurant / Hotel', { selector: 'p' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Brand Attributes' })).toBeInTheDocument()
    expect(
      screen.getByText("Default attributes by business category, plus this brand's custom ones."),
    ).toBeInTheDocument()
    expect(screen.queryByLabelText('Category filter')).not.toBeInTheDocument()
  })

  it('shows a name field and the category filter for a new brand', async () => {
    const user = userEvent.setup()
    vi.mocked(responsesApi.listResponses).mockResolvedValue([])
    vi.mocked(brandsApi.listBrandAttributes).mockResolvedValue([attribute({})])
    renderWithProviders(<BrandSettingsPage />)

    await user.selectOptions(screen.getByLabelText('Brand name'), '+ New brand')
    await user.type(screen.getByLabelText('New brand name'), 'Harbor Grill')

    expect(await screen.findByLabelText('Category filter')).toBeInTheDocument()
    await waitFor(() =>
      expect(brandsApi.listBrandAttributes).toHaveBeenCalledWith('Harbor Grill', undefined),
    )
  })

  it('shows only a compact hint (no forms) until brands load', () => {
    vi.mocked(responsesApi.listResponses).mockReturnValue(new Promise(() => {}))
    renderWithProviders(<BrandSettingsPage />)

    expect(screen.getByText('Select or add a brand above to see its settings.')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Add Custom Attribute' })).not.toBeInTheDocument()
  })
})
