import { useState, type ReactNode } from 'react'
import { useLocation } from 'react-router-dom'
import { useLocalStorage } from '@/hooks/useLocalStorage'
import { Sidebar } from './Sidebar'
import { TopBar } from './TopBar'
import { DateRangeSelect } from './DateRangeSelect'

export function AppShell({ children }: { children: ReactNode }) {
  const [collapsed, setCollapsed] = useLocalStorage('callaudit.sidebarCollapsed', false)
  const [mobile, setMobile] = useState(false)
  const { pathname } = useLocation()
  return (
    <div className="flex h-full">
      <Sidebar collapsed={collapsed} onToggle={() => setCollapsed(c => !c)} mobileOpen={mobile} onCloseMobile={() => setMobile(false)} />
      <div className="flex min-w-0 flex-1 flex-col overflow-y-auto">
        <TopBar onMenu={() => setMobile(true)} />
        <main key={pathname} className="mx-auto w-full max-w-[1500px] flex-1 px-4 py-6 lg:px-6">
          <div className="mb-4 xl:hidden"><DateRangeSelect /></div>
          {children}
        </main>
      </div>
    </div>
  )
}
