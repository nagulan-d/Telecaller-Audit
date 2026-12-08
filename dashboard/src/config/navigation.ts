import { LayoutDashboard, PhoneCall, Activity, Brain, Mic, BookOpen, Gauge, ShieldAlert, FileText, Users, BarChart3, Cpu, Database, Settings, type LucideIcon } from 'lucide-react'

export interface NavItem { path: string; label: string; icon: LucideIcon; group: string }
export const NAV: NavItem[] = [
  { path: '/', label: 'Overview', icon: LayoutDashboard, group: 'MAIN' },
  { path: '/calls', label: 'Call Management', icon: PhoneCall, group: 'MAIN' },
  { path: '/analysis', label: 'AI Call Analysis', icon: Activity, group: 'MAIN' },
  { path: '/nlp', label: 'NLP Intelligence', icon: Brain, group: 'AI INTELLIGENCE' },
  { path: '/audio', label: 'Audio Intelligence', icon: Mic, group: 'AI INTELLIGENCE' },
  { path: '/policy', label: 'Policy & Script Intelligence', icon: BookOpen, group: 'AI INTELLIGENCE' },
  { path: '/quality', label: 'Conversation Quality', icon: Gauge, group: 'AI INTELLIGENCE' },
  { path: '/risk', label: 'Risk & Anomaly Detection', icon: ShieldAlert, group: 'AI INTELLIGENCE' },
  { path: '/summaries', label: 'Call Summaries', icon: FileText, group: 'INSIGHTS' },
  { path: '/performance', label: 'Telecaller Performance', icon: Users, group: 'INSIGHTS' },
  { path: '/reports', label: 'Reports & Analytics', icon: BarChart3, group: 'INSIGHTS' },
  { path: '/models', label: 'AI Models & Processing', icon: Cpu, group: 'SYSTEM' },
  { path: '/knowledge', label: 'Knowledge Base', icon: Database, group: 'SYSTEM' },
  { path: '/settings', label: 'Settings', icon: Settings, group: 'SYSTEM' },
]
export const titleFor = (pathname: string) => {
  if (pathname.startsWith('/calls/')) return 'Call Analysis Workspace'
  return NAV.find(n => n.path === pathname)?.label ?? 'CallAudit AI'
}
