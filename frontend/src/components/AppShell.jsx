import React, { useState } from 'react'
import {
  Activity,
  BarChart2,
  BookOpen,
  Briefcase,
  CheckSquare,
  FileSpreadsheet,
  GitCompare,
  Home,
  Inbox,
  LayoutDashboard,
  Lock,
  LogOut,
  Menu,
  MessageSquare,
  Settings,
  TrendingUp,
  X,
} from 'lucide-react'

export const NAV_GROUPS = [
  {
    label: 'Overview',
    items: [{ id: 'command-center', label: 'Command Center', icon: LayoutDashboard }],
  },
  {
    label: 'Bookkeeping',
    items: [
      { id: 'capture', label: 'Capture & Post', icon: Inbox },
      { id: 'approval', label: 'Approval Queue', icon: CheckSquare },
      { id: 'ledger', label: 'Ledger & Trial Balance', icon: BookOpen },
      { id: 'reconcile', label: 'Reconciliation', icon: GitCompare },
    ],
  },
  {
    label: 'Reporting & Close',
    items: [
      { id: 'statements', label: 'Statements & Ratios', icon: FileSpreadsheet },
      { id: 'close', label: 'Period Close & Audit', icon: Lock },
    ],
  },
  {
    label: 'Intelligence',
    items: [
      { id: 'insights', label: 'Insights & Anomalies', icon: Activity },
      { id: 'forecast', label: 'Forecast & What-If', icon: TrendingUp },
      { id: 'ask', label: 'Ask Your Books', icon: MessageSquare },
    ],
  },
  {
    label: 'Platform',
    items: [
      { id: 'evaluation', label: 'Benchmarks', icon: BarChart2 },
      { id: 'business-case', label: 'Business Case', icon: Briefcase },
      { id: 'settings', label: 'Workspace Settings', icon: Settings },
    ],
  },
]

export default function AppShell({ activeTab, onSelectTab, user, meta, onLogout, onGoHome, children }) {
  const [mobileOpen, setMobileOpen] = useState(false)

  const currentItem = NAV_GROUPS.flatMap((g) => g.items).find((i) => i.id === activeTab)
  const providerLabel =
    meta?.provider && meta.provider !== 'mock'
      ? `${meta.provider.toUpperCase()} AI · Guardrails Active`
      : 'AI Autopilot · Guardrails Active'

  const SidebarContent = (
    <div className="flex flex-col h-full bg-[#0B2545] text-slate-200 w-64">
      <div className="px-5 py-5 border-b border-white/10 flex items-center justify-between">
        <button onClick={onGoHome} className="flex items-center gap-2.5 text-left cursor-pointer">
          <div className="w-8 h-8 rounded-lg bg-[#13A89E] text-white flex items-center justify-center">
            <BookOpen className="w-4 h-4" />
          </div>
          <div>
            <div className="font-bold text-sm text-white leading-tight">ReceiptBooks AI</div>
            <div className="text-[11px] text-slate-400 truncate max-w-[140px]">
              {meta?.business_name || 'Workspace'}
            </div>
          </div>
        </button>
        <button className="lg:hidden text-slate-300" onClick={() => setMobileOpen(false)}>
          <X className="w-5 h-5" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
        {NAV_GROUPS.map((grp) => (
          <div key={grp.label}>
            <div className="px-3 mb-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">
              {grp.label}
            </div>
            <div className="space-y-0.5">
              {grp.items.map((item) => {
                const Icon = item.icon
                const active = activeTab === item.id
                return (
                  <button
                    key={item.id}
                    onClick={() => {
                      onSelectTab(item.id)
                      setMobileOpen(false)
                    }}
                    className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm font-medium transition cursor-pointer ${
                      active
                        ? 'bg-[#13A89E] text-white shadow-sm'
                        : 'text-slate-300 hover:bg-white/10 hover:text-white'
                    }`}
                  >
                    <Icon className="w-4 h-4 shrink-0" />
                    <span className="truncate">{item.label}</span>
                  </button>
                )
              })}
            </div>
          </div>
        ))}
      </div>

      <div className="p-3 border-t border-white/10 space-y-2">
        <div className="flex items-center gap-2.5 px-2 py-1.5">
          <div className="w-8 h-8 rounded-full bg-teal-500/20 border border-teal-400/40 text-teal-200 flex items-center justify-center text-xs font-bold">
            {user?.avatar || 'RB'}
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-xs font-semibold text-white truncate">{user?.name}</div>
            <div className="text-[11px] text-slate-400 truncate">{user?.role}</div>
          </div>
        </div>
        <div className="grid grid-cols-2 gap-1.5">
          <button
            onClick={onGoHome}
            className="flex items-center justify-center gap-1 py-1.5 px-2 rounded-lg bg-white/5 hover:bg-white/15 text-xs text-slate-300 transition cursor-pointer"
          >
            <Home className="w-3.5 h-3.5" /> Home
          </button>
          <button
            onClick={onLogout}
            className="flex items-center justify-center gap-1 py-1.5 px-2 rounded-lg bg-white/5 hover:bg-red-500/20 text-xs text-slate-300 hover:text-red-200 transition cursor-pointer"
          >
            <LogOut className="w-3.5 h-3.5" /> Sign Out
          </button>
        </div>
      </div>
    </div>
  )

  return (
    <div className="min-h-screen flex bg-slate-50">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block shrink-0">{SidebarContent}</aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="relative z-10">{SidebarContent}</div>
          <div className="flex-1 bg-slate-900/50" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 bg-white border-b border-slate-200 px-6 flex items-center justify-between sticky top-0 z-20">
          <div className="flex items-center gap-3">
            <button
              className="lg:hidden p-1.5 rounded-lg hover:bg-slate-100 text-slate-600"
              onClick={() => setMobileOpen(true)}
            >
              <Menu className="w-5 h-5" />
            </button>
            <div>
              <h1 className="text-lg font-bold text-[#0B2545] leading-tight">
                {currentItem?.label || 'Dashboard'}
              </h1>
              <div className="text-xs text-slate-500">{meta?.business_name || 'Workspace'}</div>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-teal-50 border border-teal-200 text-[#0E8A82] text-xs font-semibold">
              <span className="w-2 h-2 rounded-full bg-[#13A89E]" />
              {providerLabel}
            </span>
          </div>
        </header>

        <main className="flex-1 p-6 max-w-7xl w-full mx-auto">{children}</main>
      </div>
    </div>
  )
}
