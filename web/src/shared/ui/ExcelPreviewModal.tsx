import { useEffect, useState } from 'react'
import { FileSpreadsheet, X } from 'lucide-react'
import { Button } from '@/shared/ui/Button'
import { ScrollArea } from '@/shared/ui/ScrollArea'

export interface ExcelPreviewSheet {
  name: string
  columns: readonly string[]
  rows: ReadonlyArray<readonly (string | number | boolean | null | undefined)[]>
}

interface ExcelPreviewModalProps {
  open: boolean
  onClose: () => void
  title: string
  sheets: readonly ExcelPreviewSheet[]
}

function formatCell(value: string | number | boolean | null | undefined): string {
  if (value === null || value === undefined || value === '') {
    return '—'
  }
  if (typeof value === 'boolean') {
    return value ? 'Yes' : 'No'
  }
  return String(value)
}

export function ExcelPreviewModal({ open, onClose, title, sheets }: ExcelPreviewModalProps) {
  const [activeIndex, setActiveIndex] = useState(0)

  useEffect(() => {
    if (!open) {
      return
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        onClose()
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [open, onClose])

  if (!open || sheets.length === 0) {
    return null
  }

  const safeIndex = activeIndex < sheets.length ? activeIndex : 0
  const activeSheet = sheets[safeIndex]

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          onClose()
        }
      }}
    >
      <div className="flex max-h-[85vh] w-full max-w-6xl flex-col overflow-hidden rounded-2xl border border-border bg-surface text-text shadow-xl">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-5 py-4">
          <div className="flex items-center gap-2.5">
            <FileSpreadsheet className="h-5 w-5 text-brand" aria-hidden="true" />
            <div>
              <h2 className="text-base font-semibold text-text">{title}</h2>
              <p className="text-xs text-muted">
                {activeSheet.rows.length} {activeSheet.rows.length === 1 ? 'row' : 'rows'} in{' '}
                {activeSheet.name}
              </p>
            </div>
          </div>
          <Button variant="ghost" size="sm" onClick={onClose} aria-label="Close Excel preview">
            <X className="h-4 w-4" aria-hidden="true" />
            Close
          </Button>
        </div>

        <div
          role="tablist"
          aria-label="Workbook sheets"
          className="flex flex-wrap gap-2 border-b border-border px-5 py-2.5"
        >
          {sheets.map((sheet, index) => {
            const isActive = index === safeIndex
            return (
              <button
                key={sheet.name}
                type="button"
                role="tab"
                aria-selected={isActive}
                onClick={() => setActiveIndex(index)}
                className={[
                  'rounded-lg px-3 py-1.5 text-xs font-medium transition-colors',
                  'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring',
                  isActive
                    ? 'bg-brand text-brand-foreground'
                    : 'text-muted hover:bg-surface-muted hover:text-text',
                ].join(' ')}
              >
                {sheet.name} ({sheet.rows.length})
              </button>
            )
          })}
        </div>

        <div className="min-h-0 flex-1 p-4">
          <ScrollArea aria-label={activeSheet.name} className="h-[58vh]">
            <table className="min-w-full divide-y divide-border text-left text-xs">
              <thead>
                <tr>
                  {activeSheet.columns.map((column) => (
                    <th
                      key={column}
                      scope="col"
                      className="sticky top-0 z-10 whitespace-nowrap border-b-2 border-border bg-surface px-3 py-2.5 font-semibold"
                    >
                      {column}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-border bg-surface">
                {activeSheet.rows.length === 0 ? (
                  <tr>
                    <td
                      colSpan={activeSheet.columns.length}
                      className="px-4 py-10 text-center text-sm text-muted"
                    >
                      No rows in this sheet.
                    </td>
                  </tr>
                ) : (
                  activeSheet.rows.map((row, rowIndex) => (
                    <tr key={rowIndex}>
                      {row.map((cell, cellIndex) => (
                        <td
                          key={cellIndex}
                          className="max-w-xs px-3 py-2 align-top text-text"
                        >
                          <span className="line-clamp-3">{formatCell(cell)}</span>
                        </td>
                      ))}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </ScrollArea>
        </div>
      </div>
    </div>
  )
}

