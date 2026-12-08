import { useNavigate } from 'react-router-dom'
import { api } from '@/services/api'
import { useResource } from '@/hooks/useResource'
import { ResourceGate } from '@/components/common/ResourceGate'
import { SeverityBadge } from '@/components/common/Badge'
import { fmtDate } from '@/utils/format'

export function NotificationPanel({ onClose }: { onClose: () => void }) {
  const state = useResource(r => api.listAlerts(r))
  const nav = useNavigate()
  return (
    <div className="absolute right-0 top-11 z-50 w-80 overflow-hidden rounded-xl border border-line bg-card shadow-card">
      <div className="border-b border-line px-4 py-2.5 text-sm font-semibold">Notifications</div>
      <div className="max-h-80 overflow-y-auto">
        <ResourceGate state={state} compact what="notifications" isEmpty={d => d.length === 0} emptyTitle="You're all caught up" emptyHint="New compliance alerts and review requests will appear here.">
          {alerts => (
            <ul className="divide-y divide-line">
              {alerts.map(a => (
                <li key={a.alert_id}>
                  <button className="w-full px-4 py-2.5 text-left hover:bg-surface" onClick={() => { nav(`/calls/${a.call_id}`); onClose() }}>
                    <div className="mb-1 flex items-center justify-between gap-2"><SeverityBadge severity={a.severity} /><span className="text-[10px] text-ink-3">{fmtDate(a.time)}</span></div>
                    <p className="text-xs text-ink-2">{a.message}</p>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </ResourceGate>
      </div>
    </div>
  )
}
