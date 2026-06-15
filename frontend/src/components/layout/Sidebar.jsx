import { NavLink } from 'react-router-dom'
import {
  LayoutGrid, ListVideo, BarChart2, AlertTriangle,
  Settings, Zap, Instagram
} from 'lucide-react'
import useBotStore from '../../store/botStore'

const NAV = [
  { to: '/accounts',  icon: LayoutGrid,    label: 'Accounts'  },
  { to: '/queue',     icon: ListVideo,     label: 'Queue'     },
  { to: '/analytics', icon: BarChart2,     label: 'Analytics' },
  { to: '/errors',    icon: AlertTriangle, label: 'Errors'    },
  { to: '/settings',  icon: Settings,      label: 'Settings'  },
]

export default function Sidebar() {
  const { botRunning, unreadErrors, automationMode } = useBotStore()

  return (
    <aside className="w-60 bg-surface-card border-r border-surface-border flex flex-col py-5 px-3 gap-1 sidebar-scroll overflow-y-auto shrink-0">
      {/* Logo */}
      <div className="flex items-center gap-2.5 px-3 mb-6">
        <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-brand-500 to-purple-500 flex items-center justify-center shadow-lg shadow-brand-900/50">
          <Instagram size={16} className="text-white" />
        </div>
        <div>
          <div className="text-sm font-bold text-white leading-tight">InstaMate</div>
          <div className="text-[10px] text-slate-500 uppercase tracking-widest">Dashboard</div>
        </div>
      </div>

      {/* Bot status pill */}
      <div className={`mx-1 mb-4 flex items-center gap-2 px-3 py-2 rounded-xl border text-xs font-medium
        ${botRunning
          ? 'bg-emerald-500/10 border-emerald-500/25 text-emerald-400'
          : 'bg-red-500/10   border-red-500/25   text-red-400'
        }`}>
        <span className={`w-1.5 h-1.5 rounded-full animate-pulse-slow
          ${botRunning ? 'bg-emerald-400' : 'bg-red-400'}`} />
        {botRunning ? 'Bot Active' : 'Bot Paused'}
        <span className="ml-auto text-[10px] opacity-60 uppercase">{automationMode}</span>
      </div>

      {/* Nav items */}
      <nav className="flex flex-col gap-0.5">
        {NAV.map(({ to, icon: Icon, label }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              isActive ? 'nav-item-active' : 'nav-item'
            }
          >
            <Icon size={16} className="shrink-0" />
            <span>{label}</span>
            {label === 'Errors' && unreadErrors > 0 && (
              <span className="ml-auto bg-red-500 text-white text-[10px] font-bold
                               rounded-full px-1.5 py-0.5 min-w-[18px] text-center">
                {unreadErrors > 99 ? '99+' : unreadErrors}
              </span>
            )}
          </NavLink>
        ))}
      </nav>

      {/* Spacer */}
      <div className="flex-1" />

      {/* Mode badge */}
      <div className="mx-1 px-3 py-2 rounded-xl bg-surface border border-surface-border text-center">
        <div className="text-[10px] text-slate-500 uppercase tracking-wide">Mode</div>
        <div className="flex items-center justify-center gap-1 mt-1">
          <Zap size={12} className="text-brand-400" />
          <span className="text-xs font-semibold text-brand-400 capitalize">{automationMode}</span>
        </div>
      </div>
    </aside>
  )
}
