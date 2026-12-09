import { useMemo, useState, type FormEvent } from 'react'
import { CheckCircle2, Loader2, Plus } from 'lucide-react'
import {
  normalizeCategoryKey,
  slugifyAttributeId,
} from '@/features/brands/attributeTree'
import {
  ATTRIBUTE_ID_MAX,
  CATEGORY_MAX,
  formatServerError,
  NAME_MAX,
  validateAttributeInput,
} from '@/features/brands/attributeValidation'
import { useCreateBrandAttribute } from '@/features/brands/useCreateBrandAttribute'
import type { ApiError } from '@/shared/api/errors'
import type { BrandAttributeItem } from '@/shared/api/types'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { Card } from '@/shared/ui/Card'
import { ErrorMessage } from '@/shared/ui/ErrorMessage'

interface AddAttributeFormProps {
  brandName: string
  categories: readonly string[]
  allAttributes: readonly BrandAttributeItem[]
}

export function AddAttributeForm({
  brandName,
  categories,
  allAttributes,
}: AddAttributeFormProps) {
  const [name, setName] = useState('')
  const [attributeId, setAttributeId] = useState('')
  const [isIdEdited, setIsIdEdited] = useState(false)
  const [category, setCategory] = useState('')
  const [parentId, setParentId] = useState('')
  const [validationError, setValidationError] = useState<ApiError | null>(null)
  const [lastAddedName, setLastAddedName] = useState<string | null>(null)

  const mutation = useCreateBrandAttribute(brandName)
  const cleanBrand = brandName.trim()

  const parentOptions = useMemo(() => {
    const key = normalizeCategoryKey(category)
    if (!key) {
      return []
    }
    return allAttributes.filter((item) => normalizeCategoryKey(item.category) === key)
  }, [allAttributes, category])

  const activeParentId = parentOptions.some((item) => item.attribute_id === parentId)
    ? parentId
    : ''

  function clearFeedback() {
    setValidationError(null)
    setLastAddedName(null)
    if (mutation.isError) {
      mutation.reset()
    }
  }

  function handleNameChange(nextName: string) {
    clearFeedback()
    setName(nextName)
    if (!isIdEdited) {
      setAttributeId(slugifyAttributeId(nextName))
    }
  }

  function handleAttributeIdChange(nextId: string) {
    clearFeedback()
    setIsIdEdited(true)
    setAttributeId(nextId)
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (mutation.isPending) {
      return
    }
    const clientError = validateAttributeInput({
      brandName: cleanBrand,
      name,
      attributeId,
      category,
      parentId: activeParentId,
    })
    if (clientError) {
      setValidationError(clientError)
      return
    }

    const submittedName = name.trim()
    setValidationError(null)
    mutation.mutate(
      {
        attribute_id: attributeId.trim(),
        name: submittedName,
        category: category.trim(),
        parent_id: activeParentId || null,
      },
      {
        onSuccess: () => {
          setName('')
          setAttributeId('')
          setIsIdEdited(false)
          setCategory('')
          setParentId('')
          setLastAddedName(submittedName)
        },
      },
    )
  }

  const displayedError =
    validationError ?? (mutation.error ? formatServerError(mutation.error) : null)

  return (
    <Card className="flex flex-col lg:h-full lg:overflow-y-auto">
      <h2 className="text-base font-semibold tracking-tight text-text">
        Add Custom Attribute
      </h2>
      <p className="mt-1 text-xs text-muted">
        Add your own attribute so the AI also tracks it for this brand, e.g. Valet Parking.
      </p>

      <form onSubmit={handleSubmit} className="mt-4 flex flex-1 flex-col gap-4">
        <div>
          <label htmlFor="attr-name-input" className="block text-xs font-medium text-text">
            Name
          </label>
          <input
            id="attr-name-input"
            type="text"
            maxLength={NAME_MAX}
            disabled={!cleanBrand || mutation.isPending}
            placeholder="e.g. Valet Parking"
            value={name}
            onChange={(event) => handleNameChange(event.target.value)}
            className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text placeholder:text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring disabled:opacity-50"
          />
        </div>

        <div>
          <label htmlFor="attr-id-input" className="block text-xs font-medium text-text">
            Attribute ID
          </label>
          <input
            id="attr-id-input"
            type="text"
            maxLength={ATTRIBUTE_ID_MAX}
            disabled={!cleanBrand || mutation.isPending}
            placeholder="e.g. valet_parking"
            value={attributeId}
            onChange={(event) => handleAttributeIdChange(event.target.value)}
            className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 font-mono text-sm text-text placeholder:text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring disabled:opacity-50"
          />
          <p className="mt-1 text-xs text-muted">
            Lowercase letters, numbers, and underscores only (<code className="font-mono">a-z0-9_</code>).
          </p>
        </div>

        <div>
          <label htmlFor="attr-category-input" className="block text-xs font-medium text-text">
            Category
          </label>
          <input
            id="attr-category-input"
            type="text"
            list="brand-category-options"
            maxLength={CATEGORY_MAX}
            disabled={!cleanBrand || mutation.isPending}
            placeholder="Select or type a category"
            value={category}
            onChange={(event) => {
              clearFeedback()
              setCategory(event.target.value)
            }}
            className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text placeholder:text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring disabled:opacity-50"
          />
          <datalist id="brand-category-options">
            {categories.map((cat) => (
              <option key={cat} value={cat} />
            ))}
          </datalist>
        </div>

        <div>
          <label htmlFor="attr-parent-select" className="block text-xs font-medium text-text">
            Parent attribute <span className="text-muted">(optional)</span>
          </label>
          <select
            id="attr-parent-select"
            disabled={!cleanBrand || mutation.isPending || parentOptions.length === 0}
            value={activeParentId}
            onChange={(event) => {
              clearFeedback()
              setParentId(event.target.value)
            }}
            className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring disabled:opacity-50"
          >
            <option value="">No parent (top-level)</option>
            {parentOptions.map((opt) => (
              <option key={opt.attribute_id} value={opt.attribute_id}>
                {opt.name} ({opt.attribute_id})
              </option>
            ))}
          </select>
        </div>

        {displayedError ? <ErrorMessage error={displayedError} /> : null}

        {lastAddedName ? (
          <Badge variant="success" className="rounded-lg px-3 py-1.5">
            <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>Added “{lastAddedName}”</span>
          </Badge>
        ) : null}

        <div className="mt-auto flex justify-end pt-2">
          <Button type="submit" disabled={!cleanBrand || mutation.isPending}>
            {mutation.isPending ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                Adding…
              </>
            ) : (
              <>
                <Plus className="h-4 w-4" aria-hidden="true" />
                Add Attribute
              </>
            )}
          </Button>
        </div>
      </form>
    </Card>
  )
}
