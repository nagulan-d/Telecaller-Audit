import { NavLink } from 'react-router-dom'
import { ChevronLeft, ChevronRight, AudioLines, X } from 'lucide-react'
import { NAV } from '@/config/navigation'
import { cn } from '@/utils/cn'

interface Props { collapsed: boolean; onToggle: () => void; mobileOpen: boolean; onCloseMobile: () => void; badges?: Record<string, number> }

export function Sidebar({ collapsed, onToggle, mobileOpen, onCloseMobile, badges = {} }: Props) {
  const groups = Array.from(new Set(NAV.map(n => n.group)))
  return (
    <>
      {mobileOpen && <div className="fixed inset-0 z-30 bg-black/60 lg:hidden" onClick={onCloseMobile} aria-hidden />}
      <aside className={cn('fixed inset-y-0 left-0 z-40 flex flex-col border-r border-line bg-sidebar transition-all duration-200 lg:static',
        collapsed ? 'lg:w-[68px]' : 'lg:w-64', 'w-64', mobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0')}>
        <div className="flex h-16 items-center gap-3 border-b border-line px-4">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand/15 text-brand-2 ring-1 ring-brand/30"><AudioLines size={18} /></span>
          {(!collapsed || mobileOpen) && (
            <div className="min-w-0 leading-tight">
              <p className="truncate text-sm font-semibold tracking-tight">CallAudit AI</p>
              <p className="truncate text-[11px] text-ink-3">Intelligent Call Auditing</p>
            </div>
          )}
          <button className="ml-auto text-ink-3 hover:text-ink lg:hidden" onClick={onCloseMobile} aria-label="Close menu"><X size={18} /></button>
        </div>

        <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
          {groups.map(g => (
            <div key={g}>
              {(!collapsed || mobileOpen) ? <p className="mb-1.5 px-2 text-[10px] font-semibold tracking-[0.14em] text-ink-3">{g}</p> : <div className="mx-2 mb-2 h-px bg-line" />}
              <ul className="space-y-0.5">
                {NAV.filter(n => n.group === g).map(n => {
                  const Icon = n.icon
                  const count = badges[n.path]
                  return (
                    <li key={n.path}>
                      <NavLink to={n.path} end={n.path === '/'} onClick={onCloseMobile} title={collapsed ? n.label : undefined}
                        className={({ isActive }) => cn('group relative flex items-center gap-3 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-colors',
                          isActive ? 'bg-brand/12 text-brand-3 ring-1 ring-brand/25' : 'text-ink-2 hover:bg-surface hover:text-ink')}>
                        <Icon size={17} className="shrink-0" />
                        {(!collapsed || mobileOpen) && <span className="truncate">{n.label}</span>}
                        {count ? <span className="ml-auto rounded-full bg-risk-critical px-1.5 text-[10px] font-semibold text-white">{count}</span> : null}
                      </NavLink>
                    </li>
                  )
                })}
              </ul>
            </div>
          ))}
        </nav>

        <button onClick={onToggle} className="hidden h-11 items-center justify-center gap-2 border-t border-line text-xs text-ink-3 hover:text-ink lg:flex" aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}>
          {collapsed ? <ChevronRight size={16} /> : <><ChevronLeft size={16} /> Collapse</>}
        </button>
      </aside>
    </>
  )
}
