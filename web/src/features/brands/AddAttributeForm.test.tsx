import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AddAttributeForm } from '@/features/brands/AddAttributeForm'
import * as brandsApi from '@/shared/api/brands'
import { renderWithProviders } from '@/test/renderWithProviders'

vi.mock('@/shared/api/brands', () => ({
  createBrandAttribute: vi.fn(),
  listBrandAttributes: vi.fn(),
}))

describe('AddAttributeForm', () => {
  afterEach(() => {
    vi.resetAllMocks()
  })

  it('auto-slugs attribute_id from the attribute name', async () => {
    const user = userEvent.setup()
    renderWithProviders(
      <AddAttributeForm
        brandName="Spice Garden"
        categories={['Restaurant / Hotel']}
        allAttributes={[]}
      />,
    )

    expect(
      screen.getByText(/Add your own attribute so the AI also tracks it for this brand/),
    ).toBeInTheDocument()
    await user.type(screen.getByLabelText('Name'), 'Valet Parking')
    expect(screen.getByLabelText('Attribute ID')).toHaveValue('valet_parking')
  })

  it('blocks invalid attribute_id patterns without calling createBrandAttribute', async () => {
    const user = userEvent.setup()
    renderWithProviders(
      <AddAttributeForm
        brandName="Spice Garden"
        categories={['Restaurant / Hotel']}
        allAttributes={[]}
      />,
    )

    await user.type(screen.getByLabelText('Name'), 'Valet Parking')
    const idInput = screen.getByLabelText('Attribute ID')
    await user.clear(idInput)
    await user.type(idInput, 'Invalid-ID!')
    await user.type(screen.getByLabelText('Category'), 'Restaurant')
    await user.click(screen.getByRole('button', { name: /Add Attribute/i }))

    expect(
      await screen.findByText(/lowercase letters, digits, and underscores only/i),
    ).toBeInTheDocument()
    expect(brandsApi.createBrandAttribute).not.toHaveBeenCalled()
  })

  it('shows "already exists" message when API returns 409', async () => {
    const user = userEvent.setup()
    vi.mocked(brandsApi.createBrandAttribute).mockRejectedValueOnce({
      status: 409,
      message: "Duplicate attribute_id 'valet_parking'",
    })

    renderWithProviders(
      <AddAttributeForm
        brandName="Spice Garden"
        categories={['Restaurant / Hotel']}
        allAttributes={[]}
      />,
    )

    await user.type(screen.getByLabelText('Name'), 'Valet Parking')
    await user.type(screen.getByLabelText('Category'), 'Restaurant')
    await user.click(screen.getByRole('button', { name: /Add Attribute/i }))

    await waitFor(() => {
      expect(brandsApi.createBrandAttribute).toHaveBeenCalledTimes(1)
    })
    expect(
      await screen.findByText('This attribute_id already exists in this category'),
    ).toBeInTheDocument()
  })
})
