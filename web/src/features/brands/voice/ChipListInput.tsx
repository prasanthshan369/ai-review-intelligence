import { useState, type KeyboardEvent } from 'react'
import { Plus, X } from 'lucide-react'

interface ChipListInputProps {
  id: string
  label: string
  hint: string
  placeholder: string
  values: readonly string[]
  onChange: (next: string[]) => void
}

/** Add/remove list of short phrases; Enter or comma adds the typed phrase. */
export function ChipListInput({ id, label, hint, placeholder, values, onChange }: ChipListInputProps) {
  const [draft, setDraft] = useState('')

  function addDraft() {
    const clean = draft.trim().replace(/,$/, '').trim()
    setDraft('')
    if (!clean || values.some((value) => value.toLowerCase() === clean.toLowerCase())) {
      return
    }
    onChange([...values, clean])
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Enter' || event.key === ',') {
      event.preventDefault()
      addDraft()
    }
  }

  return (
    <div>
      <label htmlFor={id} className="block text-xs font-medium text-text">
        {label}
      </label>
      <p className="text-xs text-muted">{hint}</p>
      <div className="mt-1 flex gap-2">
        <input
          id={id}
          type="text"
          value={draft}
          placeholder={placeholder}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={handleKeyDown}
          className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-text placeholder:text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
        />
        <button
          type="button"
          onClick={addDraft}
          aria-label={`Add to ${label}`}
          className="inline-flex shrink-0 items-center rounded-lg border border-border px-3 text-text hover:bg-brand/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>
      {values.length > 0 ? (
        <ul className="mt-2 flex flex-wrap gap-1.5" aria-label={label}>
          {values.map((value) => (
            <li
              key={value}
              className="inline-flex items-center gap-1 rounded-full border border-border bg-brand/10 py-0.5 pl-2.5 pr-1 text-xs text-text"
            >
              {value}
              <button
                type="button"
                onClick={() => onChange(values.filter((item) => item !== value))}
                aria-label={`Remove ${value}`}
                className="rounded-full p-0.5 text-muted hover:text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
              >
                <X className="h-3 w-3" aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  )
}
