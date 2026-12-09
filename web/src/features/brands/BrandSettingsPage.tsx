import { useEffect, useMemo, useState } from 'react'
import { Info, Plus, Store } from 'lucide-react'
import { AddAttributeForm } from '@/features/brands/AddAttributeForm'
import { AttributeList } from '@/features/brands/AttributeList'
import { extractCategories, inferBrandCategory } from '@/features/brands/attributeTree'
import { BrandVoiceForm } from '@/features/brands/BrandVoiceForm'
import { useBrandAttributes } from '@/features/brands/useBrandAttributes'
import { useKnownBrands } from '@/features/brands/useKnownBrands'
import { useViewportFillHeight } from '@/features/brands/useViewportFillHeight'
import { Button } from '@/shared/ui/Button'
import { Card } from '@/shared/ui/Card'

const NEW_BRAND = '__new_brand__'

const FIELD_CLASS =
  'mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text placeholder:text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring disabled:opacity-50'

export function BrandSettingsPage() {
  const [brandChoice, setBrandChoice] = useState('')
  const [newBrandInput, setNewBrandInput] = useState('')
  const [debouncedNewBrand, setDebouncedNewBrand] = useState('')
  const [selectedCategory, setSelectedCategory] = useState('')
  const [section, setSection] = useState<'attributes' | 'voice'>('attributes')
  const [voiceDirty, setVoiceDirty] = useState(false)
  const knownBrands = useKnownBrands()
  // Matches the layout's desktop bottom padding (lg:pb-8) so the page ends at the viewport edge.
  const { ref: pageRef, height: pageHeight } = useViewportFillHeight<HTMLDivElement>(32)
  // Until the user picks, open on the most recently used brand so the page starts with content.
  const effectiveChoice = brandChoice || knownBrands.mostRecentBrand
  const isNewBrand = effectiveChoice === NEW_BRAND
  const hasNoBrands = !knownBrands.isPending && knownBrands.brands.length === 0

  useEffect(() => {
    const trimmed = newBrandInput.trim()
    if (!trimmed) {
      return
    }
    const timerId = window.setTimeout(() => {
      setDebouncedNewBrand(trimmed)
    }, 400)
    return () => window.clearTimeout(timerId)
  }, [newBrandInput])

  const typedNewBrand = newBrandInput.trim() ? debouncedNewBrand : ''
  const activeBrand = isNewBrand ? typedNewBrand : effectiveChoice

  const allAttributesQuery = useBrandAttributes(activeBrand)
  const categories = useMemo(
    () => extractCategories(allAttributesQuery.data ?? []),
    [allAttributesQuery.data],
  )
  // Existing brands get their category from their own custom attributes; the filter is only
  // shown when that cannot be inferred (new brand, or custom attributes across categories).
  const inferredCategory = useMemo(
    () => (isNewBrand ? null : inferBrandCategory(allAttributesQuery.data ?? [])),
    [allAttributesQuery.data, isNewBrand],
  )
  const showCategoryFilter = Boolean(activeBrand) && inferredCategory === null

  let activeCategory = ''
  if (inferredCategory) {
    activeCategory = inferredCategory
  } else if (categories.includes(selectedCategory)) {
    activeCategory = selectedCategory
  }
  const filteredAttributesQuery = useBrandAttributes(
    activeBrand,
    activeCategory || undefined,
  )

  // Leaving the voice tab or switching brand discards unsaved voice edits, so ask first.
  function confirmDiscardVoiceEdits(): boolean {
    return !voiceDirty || window.confirm('You have unsaved brand voice changes. Discard them?')
  }

  function handleSectionChange(next: 'attributes' | 'voice') {
    if (next !== section && confirmDiscardVoiceEdits()) {
      setSection(next)
    }
  }

  function handleBrandChoice(next: string) {
    if (!confirmDiscardVoiceEdits()) {
      return
    }
    setBrandChoice(next)
    setSelectedCategory('')
    setNewBrandInput('')
    setDebouncedNewBrand('')
  }

  return (
    <div
      ref={pageRef}
      style={pageHeight === undefined || section === 'voice' ? undefined : { height: pageHeight }}
      className="flex flex-col gap-4"
    >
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
            onClick={() => handleSectionChange('attributes')}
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
            onClick={() => handleSectionChange('voice')}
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
            <select
              id="brand-name-input"
              value={effectiveChoice}
              onChange={(event) => handleBrandChoice(event.target.value)}
              className={FIELD_CLASS}
            >
              <option value="" disabled>
                {knownBrands.isPending ? 'Loading brands…' : 'Select or add a brand'}
              </option>
              {knownBrands.brands.map((brand) => (
                <option key={brand} value={brand}>
                  {brand}
                </option>
              ))}
              <option value={NEW_BRAND}>+ New brand</option>
            </select>
            {knownBrands.isError ? (
              <p className="mt-1 text-xs text-muted">
                Could not load existing brands. You can still add a new one.
              </p>
            ) : null}
          </div>

          {isNewBrand ? (
            <div>
              <label htmlFor="new-brand-input" className="block text-xs font-medium text-text">
                New brand name
              </label>
              <input
                id="new-brand-input"
                type="text"
                maxLength={255}
                autoFocus
                placeholder="e.g. Spice Garden"
                value={newBrandInput}
                onChange={(event) => setNewBrandInput(event.target.value)}
                className={FIELD_CLASS}
              />
            </div>
          ) : null}

          {inferredCategory ? (
            <div>
              <span className="block text-xs font-medium text-text">Category</span>
              <p className="mt-1 rounded-lg border border-border px-3 py-2 text-sm text-text">
                {inferredCategory}
              </p>
            </div>
          ) : null}

          {showCategoryFilter ? (
            <div>
              <label
                htmlFor="brand-category-filter"
                className="block text-xs font-medium text-text"
              >
                Category filter
              </label>
              <select
                id="brand-category-filter"
                disabled={categories.length === 0}
                value={activeCategory}
                onChange={(event) => setSelectedCategory(event.target.value)}
                className={FIELD_CLASS}
              >
                <option value="">All categories</option>
                {categories.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            </div>
          ) : null}
        </div>
      </Card>

      {!activeBrand ? (
        <Card padding="sm" className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand/10 text-brand">
              <Store className="h-4 w-4" aria-hidden="true" />
            </span>
            <p className="text-sm text-muted">
              {hasNoBrands && !isNewBrand
                ? 'No brands yet. Add one to manage its attributes and reply voice.'
                : 'Select or add a brand above to see its settings.'}
            </p>
          </div>
          {hasNoBrands && !isNewBrand ? (
            <Button type="button" onClick={() => handleBrandChoice(NEW_BRAND)}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Add your first brand
            </Button>
          ) : null}
        </Card>
      ) : section === 'attributes' ? (
        /* Two equal panels: fill remaining viewport height down to the bottom outer gap; each scrolls inside. */
        <div className="grid min-h-0 grid-cols-1 gap-4 lg:flex-1 lg:grid-cols-2">
          <div className="min-h-0 lg:h-full">
            <AttributeList
              brandName={activeBrand}
              items={filteredAttributesQuery.data}
              isPending={filteredAttributesQuery.isPending}
              isError={filteredAttributesQuery.isError}
              error={filteredAttributesQuery.error}
            />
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
        <div>
          <BrandVoiceForm brandName={activeBrand} onDirtyChange={setVoiceDirty} />
        </div>
      )}
    </div>
  )
}
