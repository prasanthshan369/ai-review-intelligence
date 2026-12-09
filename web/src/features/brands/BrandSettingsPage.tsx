import { useEffect, useMemo, useState } from 'react'
import { Info } from 'lucide-react'
import { AddAttributeForm } from '@/features/brands/AddAttributeForm'
import { AttributeList } from '@/features/brands/AttributeList'
import { extractCategories } from '@/features/brands/attributeTree'
import { BrandVoiceForm } from '@/features/brands/BrandVoiceForm'
import { useBrandAttributes } from '@/features/brands/useBrandAttributes'
import { Card } from '@/shared/ui/Card'

export function BrandSettingsPage() {
  const [brandInput, setBrandInput] = useState('')
  const [debouncedBrand, setDebouncedBrand] = useState('')
  const [selectedCategory, setSelectedCategory] = useState('')
  const [section, setSection] = useState<'attributes' | 'voice'>('attributes')

  useEffect(() => {
    const trimmed = brandInput.trim()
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
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="page-title text-xl font-semibold tracking-tight text-text">Brand Settings</h1>
          <p className="mt-1 flex items-center gap-1.5 text-xs text-muted">
            <Info className="h-3.5 w-3.5 shrink-0 text-info" aria-hidden="true" />
            <span>
              {section === 'attributes'
                ? 'New attributes apply to jobs uploaded after you add them.'
                : 'Brand voice settings apply to reply jobs generated for this brand.'}
            </span>
          </p>
        </div>
        <div
          role="tablist"
          aria-label="Brand settings sections"
          className="inline-flex items-center gap-1.5 rounded-xl border border-border p-1"
        >
          <button
            type="button"
            role="tab"
            aria-selected={section === 'attributes'}
            onClick={() => setSection('attributes')}
            className={[
              'inline-flex items-center justify-center rounded-lg px-4 py-2 text-sm font-medium transition-colors',
              'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2 focus-visible:ring-offset-bg',
              section === 'attributes'
                ? 'bg-brand text-brand-foreground hover:bg-brand-hover'
                : 'bg-transparent text-muted hover:bg-brand/10 hover:text-text',
            ].join(' ')}
          >
            Sentiment &amp; Attributes
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={section === 'voice'}
            onClick={() => setSection('voice')}
            className={[
              'inline-flex items-center justify-center rounded-lg px-4 py-2 text-sm font-medium transition-colors',
              'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2 focus-visible:ring-offset-bg',
              section === 'voice'
                ? 'bg-brand text-brand-foreground hover:bg-brand-hover'
                : 'bg-transparent text-muted hover:bg-brand/10 hover:text-text',
            ].join(' ')}
          >
            Brand Voice &amp; Replies
          </button>
        </div>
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

      {!activeBrand ? (
        <div className="lg:h-[calc(100dvh-19.25rem)] lg:min-h-[28rem]">
          {section === 'attributes' ? (
            <AttributeList
              brandName=""
              items={undefined}
              isPending={false}
              isError={false}
              error={null}
            />
          ) : (
            <BrandVoiceForm brandName="" />
          )}
        </div>
      ) : section === 'attributes' ? (
        /* Two equal panels: fill remaining viewport height down to the bottom outer gap; each scrolls inside. */
        <div className="grid grid-cols-1 gap-6 lg:h-[calc(100dvh-19.25rem)] lg:min-h-[28rem] lg:grid-cols-2">
          <div className="flex min-h-0 flex-col gap-2 lg:h-full">
            <p className="text-xs text-muted">
              Default attributes by business category, plus this brand&apos;s custom ones.
            </p>
            <div className="min-h-0 flex-1">
              <AttributeList
                brandName={activeBrand}
                items={filteredAttributesQuery.data}
                isPending={filteredAttributesQuery.isPending}
                isError={filteredAttributesQuery.isError}
                error={filteredAttributesQuery.error}
              />
            </div>
          </div>
          <div className="min-h-0 lg:h-full">
            <AddAttributeForm
              brandName={activeBrand}
              categories={categories}
              allAttributes={allAttributesQuery.data ?? []}
            />
          </div>
        </div>
      ) : (
        <BrandVoiceForm brandName={activeBrand} />
      )}
    </div>
  )
}
