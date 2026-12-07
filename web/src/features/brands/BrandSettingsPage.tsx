import { useEffect, useMemo, useState } from 'react'
import { Info } from 'lucide-react'
import { AddAttributeForm } from '@/features/brands/AddAttributeForm'
import { AttributeList } from '@/features/brands/AttributeList'
import { extractCategories } from '@/features/brands/attributeTree'
import { useBrandAttributes } from '@/features/brands/useBrandAttributes'
import { Card } from '@/shared/ui/Card'

const BRAND_STORAGE_KEY = 'brand_settings_last_brand'

function readSavedBrand(): string {
  try {
    return localStorage.getItem(BRAND_STORAGE_KEY)?.trim() ?? ''
  } catch {
    return ''
  }
}

export function BrandSettingsPage() {
  const [brandInput, setBrandInput] = useState<string>(readSavedBrand)
  const [debouncedBrand, setDebouncedBrand] = useState<string>(() => readSavedBrand())
  const [selectedCategory, setSelectedCategory] = useState('')

  useEffect(() => {
    const trimmed = brandInput.trim()
    try {
      if (trimmed) {
        localStorage.setItem(BRAND_STORAGE_KEY, trimmed)
      } else {
        localStorage.removeItem(BRAND_STORAGE_KEY)
      }
    } catch {
      // Ignore storage errors in restricted browser contexts.
    }

    if (!trimmed) {
      return
    }
    const timerId = window.setTimeout(() => {
      setDebouncedBrand(trimmed)
    }, 400)
    return () => window.clearTimeout(timerId)
  }, [brandInput])

  const activeBrand = brandInput.trim() ? debouncedBrand : ''

  const allAttributesQuery = useBrandAttributes(activeBrand)
  const categories = useMemo(
    () => extractCategories(allAttributesQuery.data ?? []),
    [allAttributesQuery.data],
  )

  const activeCategory = categories.includes(selectedCategory) ? selectedCategory : ''
  const filteredAttributesQuery = useBrandAttributes(
    activeBrand,
    activeCategory || undefined,
  )

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-text">Brand Settings</h1>
        <p className="mt-1 flex items-center gap-1.5 text-xs text-muted">
          <Info className="h-3.5 w-3.5 shrink-0 text-info" aria-hidden="true" />
          <span>New attributes apply to jobs uploaded after you add them.</span>
        </p>
      </div>

      <Card padding="sm">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="brand-name-input" className="block text-xs font-medium text-text">
              Brand name
            </label>
            <input
              id="brand-name-input"
              type="text"
              maxLength={255}
              placeholder="e.g. Spice Garden"
              value={brandInput}
              onChange={(event) => setBrandInput(event.target.value)}
              className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text placeholder:text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
            />
          </div>

          <div>
            <label
              htmlFor="brand-category-filter"
              className="block text-xs font-medium text-text"
            >
              Category filter
            </label>
            <select
              id="brand-category-filter"
              disabled={!activeBrand || categories.length === 0}
              value={activeCategory}
              onChange={(event) => setSelectedCategory(event.target.value)}
              className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring disabled:opacity-50"
            >
              <option value="">All categories</option>
              {categories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
          </div>
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="lg:relative lg:col-span-7">
          <div className="lg:absolute lg:inset-0">
            <AttributeList
              brandName={activeBrand}
              items={filteredAttributesQuery.data}
              isPending={filteredAttributesQuery.isPending}
              isError={filteredAttributesQuery.isError}
              error={filteredAttributesQuery.error}
            />
          </div>
        </div>
        <div className="self-start lg:sticky lg:top-4 lg:col-span-5">
          <AddAttributeForm
            brandName={activeBrand}
            categories={categories}
            allAttributes={allAttributesQuery.data ?? []}
          />
        </div>
      </div>
    </div>
  )
}
