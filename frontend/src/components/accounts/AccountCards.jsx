import { useQuery } from '@tanstack/react-query'
import { Users, TrendingUp, AlertCircle, CheckCircle2, PauseCircle, XCircle } from 'lucide-react'
import { fetchAccounts } from '../../api/client'

const STATUS_CONFIG = {
  active:         { icon: CheckCircle2, color: 'text-emerald-400', badge: 'badge-green',  label: 'Active'  },
  paused:         { icon: PauseCircle,  color: 'text-amber-400',   badge: 'badge-yellow', label: 'Paused'  },
  action_blocked: { icon: AlertCircle,  color: 'text-red-400',     badge: 'badge-red',    label: 'Blocked' },
  banned:         { icon: XCircle,      color: 'text-red-500',     badge: 'badge-red',    label: 'Banned'  },
}

const NICHE_COLORS = {
  easy_money:    'from-amber-500 to-orange-500',
  fitness:       'from-blue-500 to-cyan-500',
  entertainment: 'from-purple-500 to-pink-500',
  education:     'from-green-500 to-emerald-500',
  food:          'from-red-500 to-rose-500',
}

function AccountCard({ account }) {
  const { icon: Icon, badge, label } = STATUS_CONFIG[account.status] || STATUS_CONFIG.active
  const gradClass = NICHE_COLORS[account.niche_name?.toLowerCase().replace(/\s/g,'_')]
                 || 'from-brand-500 to-purple-500'

  return (
    <div className="card-hover animate-slide-up">
      {/* Header gradient strip */}
      <div className={`h-1.5 rounded-full bg-gradient-to-r ${gradClass} mb-4`} />

      {/* Avatar + Status */}
      <div className="flex items-start justify-between mb-3">
        <div className={`w-11 h-11 rounded-2xl bg-gradient-to-br ${gradClass}
                         flex items-center justify-center text-white font-bold text-lg shadow-lg`}>
          {account.username[0].toUpperCase()}
        </div>
        <span className={badge}>{label}</span>
      </div>

      {/* Username + niche */}
      <div className="mb-4">
        <div className="font-semibold text-white">@{account.username}</div>
        <div className="text-xs text-slate-500 capitalize mt-0.5">{account.niche_name}</div>
      </div>

      {/* Stats row */}
      <div className="grid grid-cols-3 gap-2">
        <Stat label="Followers" value={fmt(account.follower_count)} />
        <Stat label="Posts"     value={account.posts_count}         />
        <Stat label="Eng. Rate" value={`${account.avg_engagement_rate.toFixed(1)}%`} />
      </div>

      {/* Last post */}
      {account.last_post_at && (
        <div className="mt-3 pt-3 border-t border-surface-border text-[11px] text-slate-500">
          Last post: {new Date(account.last_post_at).toLocaleDateString()}
        </div>
      )}

      {/* Action block warning */}
      {account.status === 'action_blocked' && account.action_block_resume_at && (
        <div className="mt-2 p-2 rounded-lg bg-red-500/10 border border-red-500/20
                        text-[11px] text-red-400 flex items-center gap-1.5">
          <AlertCircle size={11} />
          Resumes: {new Date(account.action_block_resume_at).toLocaleString()}
        </div>
      )}
    </div>
  )
}

function Stat({ label, value }) {
  return (
    <div className="bg-surface rounded-xl p-2 text-center">
      <div className="text-sm font-semibold text-white">{value}</div>
      <div className="text-[10px] text-slate-500 mt-0.5">{label}</div>
    </div>
  )
}

function fmt(n) {
  if (n >= 1_000_000) return `${(n/1_000_000).toFixed(1)}M`
  if (n >= 1_000)     return `${(n/1_000).toFixed(1)}K`
  return String(n)
}

export default function AccountCards() {
  const { data: accounts, isLoading, error } = useQuery({
    queryKey:       ['accounts'],
    queryFn:        fetchAccounts,
    refetchInterval: 60_000,
  })

  if (isLoading) return (
    <div>
      <PageHeader />
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
        {[...Array(4)].map((_, i) => (
          <div key={i} className="card h-52 skeleton" />
        ))}
      </div>
    </div>
  )

  if (error) return (
    <div className="flex items-center justify-center h-64">
      <div className="text-red-400 text-sm">Failed to load accounts: {error.message}</div>
    </div>
  )

  const active  = accounts?.filter(a => a.status === 'active').length  ?? 0
  const total   = accounts?.length ?? 0

  return (
    <div>
      <PageHeader />

      {/* Summary stats */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-6">
        <div className="stat-card">
          <div className="stat-label">Total Accounts</div>
          <div className="stat-value">{total}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Active</div>
          <div className="stat-value text-emerald-400">{active}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Total Followers</div>
          <div className="stat-value">{fmt(accounts?.reduce((s, a) => s + a.follower_count, 0) ?? 0)}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Avg Engagement</div>
          <div className="stat-value">
            {accounts?.length
              ? `${(accounts.reduce((s,a) => s + a.avg_engagement_rate, 0) / accounts.length).toFixed(1)}%`
              : '0%'}
          </div>
        </div>
      </div>

      {/* Account cards grid */}
      {accounts?.length === 0 ? (
        <div className="card text-center py-16">
          <Users size={48} className="mx-auto text-slate-600 mb-3" />
          <div className="text-slate-400 font-medium">No accounts added yet</div>
          <div className="text-slate-600 text-sm mt-1">Go to Settings → Accounts to add your Instagram accounts</div>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {accounts?.map(acc => <AccountCard key={acc.id} account={acc} />)}
        </div>
      )}
    </div>
  )
}

function PageHeader() {
  return (
    <div className="mb-6">
      <h1 className="section-title gradient-text">Account Overview</h1>
      <p className="section-subtitle mt-1">Monitor all your Instagram accounts at a glance</p>
    </div>
  )
}
