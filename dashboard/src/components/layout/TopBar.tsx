import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Bell, Menu, RefreshCw, UserRound } from 'lucide-react'
import { titleFor } from '@/config/navigation'
import { useApp } from '@/context/AppContext'
import { SearchInput } from '@/components/common/Fields'
import { DateRangeSelect } from './DateRangeSelect'
import { NotificationPanel } from './NotificationPanel'

export function TopBar({ onMenu }: { onMenu: () => void }) {
  const { pathname } = useLocation()
  const nav = useNavigate()
  const { refresh, setGlobalSearch } = useApp()
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  const [spin, setSpin] = useState(false)
  const box = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const h = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false) }
    document.addEventListener('mousedown', h)
    return () => document.removeEventListener('mousedown', h)
  }, [])

  const title = titleFor(pathname)
  return (
    <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-line bg-bg/85 px-4 backdrop-blur lg:px-6">
      <button className="text-ink-2 hover:text-ink lg:hidden" onClick={onMenu} aria-label="Open menu"><Menu size={20} /></button>
      <div className="hidden min-w-0 md:block">
        <p className="text-[11px] text-ink-3"><Link to="/" className="hover:text-ink-2">CallAudit AI</Link> / {title}</p>
        <h2 className="truncate text-sm font-semibold">{title}</h2>
      </div>
      <form className="ml-auto w-full max-w-xs" onSubmit={e => { e.preventDefault(); setGlobalSearch(q); nav('/calls') }}>
        <SearchInput placeholder="Search calls, telecallers…" value={q} onChange={e => setQ(e.target.value)} aria-label="Global search" />
      </form>
      <div className="hidden xl:block"><DateRangeSelect /></div>
      <button aria-label="Refresh data" title="Refresh data" className="flex h-9 w-9 items-center justify-center rounded-lg border border-line bg-surface text-ink-2 hover:text-ink"
        onClick={() => { refresh(); setSpin(true); setTimeout(() => setSpin(false), 700) }}>
        <RefreshCw size={15} className={spin ? 'animate-spin' : ''} />
      </button>
      <div className="relative" ref={box}>
        <button aria-label="Notifications" className="flex h-9 w-9 items-center justify-center rounded-lg border border-line bg-surface text-ink-2 hover:text-ink" onClick={() => setOpen(o => !o)}><Bell size={15} /></button>
        {open && <NotificationPanel onClose={() => setOpen(false)} />}
      </div>
      <div className="flex h-9 w-9 items-center justify-center rounded-full border border-line bg-surface text-ink-3" title="Profile placeholder (no authentication)"><UserRound size={16} /></div>
    </header>
  )
}
