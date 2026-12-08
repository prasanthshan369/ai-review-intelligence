import { useMemo } from 'react'
import { useTable } from '@tanstack/react-table'
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight } from 'lucide-react'
import {
  GLOBAL_FILTER_COLUMN_IDS,
  reviewTableColumns,
  reviewTableFeatures,
} from '@/features/results/reviewTableColumns'
import { ReviewTableToolbar } from '@/features/results/ReviewTableToolbar'
import type { ReviewRow } from '@/features/results/selectors'
import { Button } from '@/shared/ui/Button'
import { Card } from '@/shared/ui/Card'
import { ScrollArea } from '@/shared/ui/ScrollArea'

interface ReviewTableProps {
  rows: readonly ReviewRow[]
  selectedBusiness?: string
  onSelectRow: (row: ReviewRow, triggerEl: HTMLElement) => void
}

export function ReviewTable({ rows, selectedBusiness, onSelectRow }: ReviewTableProps) {
  const businessRows = useMemo(() => {
    const clean = selectedBusiness?.trim()
    if (!clean) {
      return [...rows]
    }
    return rows.filter((row) => row.business_name === clean)
  }, [rows, selectedBusiness])

  const table = useTable({
    features: reviewTableFeatures,
    columns: reviewTableColumns,
    data: businessRows,
    initialState: {
      pagination: { pageIndex: 0, pageSize: 7 },
    },
    globalFilterFn: 'includesString',
    getColumnCanGlobalFilter: (column) => GLOBAL_FILTER_COLUMN_IDS.has(column.id),
  })

  const searchValue =
    typeof table.state.globalFilter === 'string' ? table.state.globalFilter : ''
  const sentimentFilter =
    (table.getColumn('sentiment')?.getFilterValue() as string | undefined) ?? ''
  const statusFilter =
    (table.getColumn('status')?.getFilterValue() as string | undefined) ?? ''
  const hasFilters = Boolean(searchValue || sentimentFilter || statusFilter)

  const pageRows = table.getRowModel().rows
  const filteredTotal = table.getFilteredRowModel().rows.length
  const pageIndex = table.state.pagination.pageIndex
  const pageCount = Math.max(1, table.getPageCount())

  function clearFilters() {
    table.setGlobalFilter('')
    table.resetColumnFilters()
  }

  return (
    <Card padding="sm" className="space-y-4">
      <ReviewTableToolbar
        searchValue={searchValue}
        onSearchChange={(value) => table.setGlobalFilter(value)}
        sentimentFilter={sentimentFilter}
        onSentimentFilterChange={(value) => table.getColumn('sentiment')?.setFilterValue(value)}
        statusFilter={statusFilter}
        onStatusFilterChange={(value) => table.getColumn('status')?.setFilterValue(value)}
        hasFilters={hasFilters}
        onClearFilters={clearFilters}
      />

      <ScrollArea aria-label="Reviews table">
        <table className="min-w-full divide-y divide-border text-left text-sm">
          <thead className="text-xs text-text">
            {table.getHeaderGroups().map((headerGroup) => (
              <tr key={headerGroup.id}>
                {headerGroup.headers.map((header) => {
                  const canSort = header.column.getCanSort()
                  const sorted = header.column.getIsSorted()
                  const ariaSort = sorted === 'asc'
                    ? 'ascending'
                    : sorted === 'desc'
                      ? 'descending'
                      : canSort
                        ? 'none'
                        : undefined

                  return (
                    <th
                      key={header.id}
                      scope="col"
                      aria-sort={ariaSort}
                      className="sticky top-0 z-10 whitespace-nowrap border-b-2 border-border bg-surface px-4 py-3 font-semibold"
                    >
                      {header.isPlaceholder ? null : canSort ? (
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
                  colSpan={reviewTableColumns.length}
                  className="px-4 py-10 text-center text-sm text-muted"
                >
                  {businessRows.length === 0
                    ? 'No reviews available for this selection.'
                    : 'No reviews match the current search or filters.'}
                </td>
              </tr>
            ) : (
              pageRows.map((row) => (
                <tr
                  key={row.id}
                  tabIndex={0}
                  aria-label={`Inspect review ${row.original.review_id}`}
                  onClick={(event) => onSelectRow(row.original, event.currentTarget)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') {
                      event.preventDefault()
                      onSelectRow(row.original, event.currentTarget)
                    }
                  }}
                  className="cursor-pointer transition-colors hover:bg-surface-muted focus-visible:bg-surface-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-focus-ring"
                >
                  {row.getAllCells().map((cell) => (
                    <td key={cell.id} className="px-4 py-3 align-top">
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
          {filteredTotal} {filteredTotal === 1 ? 'review' : 'reviews'} · Page {pageIndex + 1} of{' '}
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
