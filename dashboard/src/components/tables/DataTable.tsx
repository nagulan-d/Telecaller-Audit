import { useMemo, useState, type ReactNode } from 'react'
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight } from 'lucide-react'
import { cn } from '@/utils/cn'
import { EmptyState } from '@/components/common/EmptyState'

export interface Column<T> {
  key: string; header: string
  render?: (row: T) => ReactNode
  sortValue?: (row: T) => string | number | null   // presence makes the column sortable
  className?: string
}
interface Props<T> {
  columns: Column<T>[]; rows: T[]; rowKey: (r: T) => string
  onRowClick?: (r: T) => void
  pageSize?: number
  emptyTitle?: string; emptyHint?: string
}

export function DataTable<T>({ columns, rows, rowKey, onRowClick, pageSize = 8, emptyTitle = 'No records', emptyHint }: Props<T>) {
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 } | null>(null)
  const [page, setPage] = useState(0)

  const sorted = useMemo(() => {
    const col = columns.find(c => c.key === sort?.key)
    if (!sort || !col?.sortValue) return rows
    const sv = col.sortValue
    return [...rows].sort((a, b) => {
      const x = sv(a), y = sv(b)
      if (x == null) return 1
      if (y == null) return -1
      const cmp = typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y))
      return cmp * sort.dir
    })
  }, [rows, sort, columns])

  const pages = Math.max(1, Math.ceil(sorted.length / pageSize))
  const cur = Math.min(page, pages - 1)
  const slice = sorted.slice(cur * pageSize, cur * pageSize + pageSize)

  if (rows.length === 0) return <EmptyState compact title={emptyTitle} description={emptyHint} />
  return (
    <div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] text-left text-[13px]">
          <thead>
            <tr className="border-b border-line text-[11px] uppercase tracking-wide text-ink-3">
              {columns.map(c => (
                <th key={c.key} className={cn('px-4 py-2.5 font-medium', c.className)}>
                  {c.sortValue ? (
                    <button className="inline-flex items-center gap-1 hover:text-ink-2" onClick={() => setSort(s => s?.key === c.key ? { key: c.key, dir: (s.dir * -1) as 1 | -1 } : { key: c.key, dir: 1 })}>
                      {c.header}{sort?.key === c.key && (sort.dir === 1 ? <ArrowUp size={11} /> : <ArrowDown size={11} />)}
                    </button>
                  ) : c.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {slice.map(r => (
              <tr key={rowKey(r)} onClick={onRowClick ? () => onRowClick(r) : undefined}
                className={cn('border-b border-line/60 last:border-0', onRowClick && 'cursor-pointer hover:bg-surface/70')}>
                {columns.map(c => <td key={c.key} className={cn('px-4 py-2.5 text-ink-2', c.className)}>{c.render ? c.render(r) : String((r as unknown as Record<string, unknown>)[c.key] ?? '—')}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex items-center justify-between border-t border-line px-4 py-2 text-xs text-ink-3">
        <span>{sorted.length} record{sorted.length === 1 ? '' : 's'}</span>
        <div className="flex items-center gap-2">
          <button className="rounded p-1 hover:bg-surface disabled:opacity-40" disabled={cur === 0} onClick={() => setPage(cur - 1)} aria-label="Previous page"><ChevronLeft size={15} /></button>
          <span>Page {cur + 1} / {pages}</span>
          <button className="rounded p-1 hover:bg-surface disabled:opacity-40" disabled={cur >= pages - 1} onClick={() => setPage(cur + 1)} aria-label="Next page"><ChevronRight size={15} /></button>
        </div>
      </div>
    </div>
  )
}
