import { ChevronRight } from 'lucide-react'
export function PipelineFlow({ steps, statusByStep }: { steps: string[]; statusByStep?: Record<string, string> }) {
  return (
    <ol className="flex flex-wrap items-center gap-y-3">
      {steps.map((s, i) => (
        <li key={s} className="flex items-center">
          <div className="rounded-lg border border-line bg-surface px-3 py-2 text-xs font-medium text-ink-2">
            <span className="mr-2 text-[10px] text-brand-2">{String(i + 1).padStart(2, '0')}</span>{s}
            {statusByStep?.[s] && <span className="ml-2 text-[10px] text-ink-3">{statusByStep[s]}</span>}
          </div>
          {i < steps.length - 1 && <ChevronRight size={16} className="mx-1 text-ink-3" />}
        </li>
      ))}
    </ol>
  )
}
