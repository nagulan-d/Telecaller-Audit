import { cn } from '@/utils/cn'
export interface TabDef { id: string; label: string; count?: number }
export function Tabs({ tabs, value, onChange }: { tabs: TabDef[]; value: string; onChange: (id: string) => void }) {
  return (
    <div role="tablist" className="flex gap-1 overflow-x-auto border-b border-line">
      {tabs.map(t => (
        <button key={t.id} role="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)}
          className={cn('-mb-px whitespace-nowrap border-b-2 px-3.5 py-2.5 text-sm font-medium transition-colors',
            value === t.id ? 'border-brand text-brand-2' : 'border-transparent text-ink-3 hover:text-ink-2')}>
          {t.label}{t.count != null && <span className="ml-1.5 rounded bg-surface px-1.5 text-[10px] text-ink-2">{t.count}</span>}
        </button>
      ))}
    </div>
  )
}
