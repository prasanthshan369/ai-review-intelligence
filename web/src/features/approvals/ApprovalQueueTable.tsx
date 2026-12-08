import { useMemo, useState } from 'react'
import { useTable } from '@tanstack/react-table'
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight, Search } from 'lucide-react'
import {
  approvalQueueColumns,
  approvalQueueFeatures,
} from '@/features/approvals/approvalQueueColumns'
import {
  filterResponses,
  QUEUE_FILTERS,
  type QueueFilter,
} from '@/features/approvals/responseSelectors'
import type { ResponseItem } from '@/shared/api/types'
import { Button } from '@/shared/ui/Button'
import { Card } from '@/shared/ui/Card'
import { ScrollArea } from '@/shared/ui/ScrollArea'

interface ApprovalQueueTableProps {
  items: readonly ResponseItem[]
  filter: QueueFilter
  onFilterChange: (filter: QueueFilter) => void
  onSelect: (item: ResponseItem, triggerEl: HTMLElement) => void
}

export function ApprovalQueueTable({
  items,
  filter,
  onFilterChange,
  onSelect,
}: ApprovalQueueTableProps) {
  const [search, setSearch] = useState('')

  const rows = useMemo(() => {
    const filtered = filterResponses(items, filter)
    const query = search.trim().toLowerCase()
    if (!query) {
      return filtered
    }
    return filtered.filter((item) => {
      const replyText = item.reply?.generated_response ?? ''
      return (
        item.review_id.toLowerCase().includes(query) ||
        item.business_name.toLowerCase().includes(query) ||
        item.review.review_text.toLowerCase().includes(query) ||
        replyText.toLowerCase().includes(query)
      )
    })
  }, [items, filter, search])

  const table = useTable({
    features: approvalQueueFeatures,
    columns: approvalQueueColumns,
    data: rows,
    // 6 single-line rows keep the whole page (tiles, tabs, table, bottom gap) on a laptop screen.
    initialState: { pagination: { pageIndex: 0, pageSize: 7 } },
  })

  const pageRows = table.getRowModel().rows
  const pageIndex = table.state.pagination.pageIndex
  const pageCount = Math.max(1, table.getPageCount())

  return (
    <Card padding="sm" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="group" aria-label="Approval queue filter" className="flex flex-wrap gap-2">
          {QUEUE_FILTERS.map((option) => (
            <Button
              key={option}
              size="sm"
              variant={option === filter ? 'primary' : 'secondary'}
              aria-pressed={option === filter}
              onClick={() => {
                table.setPageIndex(0)
                onFilterChange(option)
              }}
            >
              {option}
            </Button>
          ))}
        </div>

        <label className="relative flex w-full items-center sm:w-64">
          <Search
            className="pointer-events-none absolute left-2.5 h-3.5 w-3.5 text-muted"
            aria-hidden="true"
          />
          <input
            type="search"
            value={search}
            onChange={(event) => {
              table.setPageIndex(0)
              setSearch(event.target.value)
            }}
            placeholder="Search ID, business, or text…"
            aria-label="Search approval queue"
            className="w-full rounded-lg border border-border bg-surface py-1.5 pr-3 pl-8 text-xs text-text placeholder:text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
          />
        </label>
      </div>

      {/* Fixed height (header + 7 rows) so switching filters or an empty result never
          makes the page jump; the empty message is centred in the same area. */}
      <ScrollArea aria-label="Approval queue" className="h-[29.5rem]">
        <table
          className={`min-w-full divide-y divide-border text-left text-sm ${pageRows.length === 0 ? 'h-full' : ''}`}
        >
          <thead className="text-xs text-text">
            {table.getHeaderGroups().map((headerGroup) => (
              <tr key={headerGroup.id}>
                {headerGroup.headers.map((header) => {
                  const canSort = header.column.getCanSort()
                  const sorted = header.column.getIsSorted()
                  return (
                    <th
                      key={header.id}
                      scope="col"
                      aria-sort={
                        sorted === 'asc' ? 'ascending' : sorted === 'desc' ? 'descending' : undefined
                      }
                      className="sticky top-0 z-10 whitespace-nowrap border-b-2 border-border bg-surface px-4 py-3 font-semibold"
                    >
                      {canSort ? (
                        <button
                          type="button"
                          onClick={header.column.getToggleSortingHandler()}
                          className="inline-flex items-center gap-1 rounded font-semibold text-text transition-opacity hover:opacity-80 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring"
                        >
                          <table.FlexRender header={header} />
                          {sorted === 'asc' ? (
                            <ArrowUp className="h-3.5 w-3.5" aria-hidden="true" />
                          ) : sorted === 'desc' ? (
                            <ArrowDown className="h-3.5 w-3.5" aria-hidden="true" />
                          ) : (
                            <ArrowUpDown className="h-3.5 w-3.5 opacity-50" aria-hidden="true" />
                          )}
                        </button>
                      ) : (
                        <table.FlexRender header={header} />
                      )}
                    </th>
                  )
                })}
              </tr>
            ))}
          </thead>
          <tbody className="divide-y divide-border bg-surface">
            {pageRows.length === 0 ? (
              <tr>
                <td
                  colSpan={approvalQueueColumns.length}
                  className="px-4 py-10 text-center align-middle text-sm text-muted"
                >
                  {items.length === 0
                    ? 'No generated responses yet.'
                    : search.trim()
                      ? 'No responses match your search.'
                      : `No responses match the "${filter}" filter.`}
                </td>
              </tr>
            ) : (
              pageRows.map((row) => (
                <tr
                  key={row.id}
                  tabIndex={0}
                  aria-label={`Open response for review ${row.original.review_id}`}
                  onClick={(event) => onSelect(row.original, event.currentTarget)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') {
                      event.preventDefault()
                      onSelect(row.original, event.currentTarget)
                    }
                  }}
                  className="cursor-pointer transition-colors hover:bg-surface-muted focus-visible:bg-surface-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-focus-ring"
                >
                  {row.getAllCells().map((cell) => (
                    <td key={cell.id} className="px-4 py-2.5 align-top">
                      <table.FlexRender cell={cell} />
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </ScrollArea>

      <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-muted">
        <span>
          {rows.length} {rows.length === 1 ? 'response' : 'responses'} · Page {pageIndex + 1} of{' '}
          {pageCount}
        </span>
        <div className="flex items-center gap-2">
          <Button
            variant="secondary"
            size="sm"
            onClick={() => table.previousPage()}
            disabled={!table.getCanPreviousPage()}
          >
            <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Previous
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => table.nextPage()}
            disabled={!table.getCanNextPage()}
          >
            Next
            <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>
        </div>
      </div>
    </Card>
  )
}
