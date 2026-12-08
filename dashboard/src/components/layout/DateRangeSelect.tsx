import { CalendarDays } from 'lucide-react'
import { useApp } from '@/context/AppContext'

const PRESETS = [['today', 'Today'], ['7d', 'Last 7 days'], ['30d', 'Last 30 days'], ['90d', 'Last 90 days'], ['custom', 'Custom range']] as const

export function DateRangeSelect() {
  const { range, setRange } = useApp()
  const input = 'h-9 rounded-lg border border-line bg-surface px-2 text-xs text-ink outline-none focus:border-brand/60'
  return (
    <div className="flex items-center gap-2">
      <div className="relative">
        <CalendarDays size={14} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-ink-3" />
        <select aria-label="Date range" value={range.preset} onChange={e => setRange({ preset: e.target.value })}
          className="h-9 appearance-none rounded-lg border border-line bg-surface pl-8 pr-3 text-xs text-ink outline-none focus:border-brand/60">
          {PRESETS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </div>
      {range.preset === 'custom' && (
        <>
          <input aria-label="From" type="date" className={input} value={range.from ?? ''} onChange={e => setRange({ ...range, from: e.target.value })} />
          <input aria-label="To" type="date" className={input} value={range.to ?? ''} onChange={e => setRange({ ...range, to: e.target.value })} />
        </>
      )}
    </div>
  )
}
