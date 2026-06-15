import { useQuery } from '@tanstack/react-query'
import { TrendingUp, Heart, MessageCircle, Eye } from 'lucide-react'
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts'
import { fetchAnalyticsSummary, fetchGrowthData, fetchTopPosts } from '../../api/client'

function StatCard({ label, value, icon: Icon, color = 'text-brand-400' }) {
  return (
    <div className="stat-card">
      <div className="flex items-center justify-between mb-2">
        <span className="stat-label">{label}</span>
        <Icon size={16} className={color} />
      </div>
      <div className="stat-value">{value}</div>
    </div>
  )
}

const CustomTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null
  return (
    <div className="bg-surface-card border border-surface-border rounded-xl p-3 text-xs shadow-xl">
      <div className="text-slate-400 mb-1">{label}</div>
      {payload.map(p => (
        <div key={p.name} className="text-white font-semibold">
          {p.name}: {p.value?.toLocaleString()}
        </div>
      ))}
    </div>
  )
}

export default function Analytics() {
  const { data: summary } = useQuery({ queryKey: ['analytics-summary'], queryFn: fetchAnalyticsSummary, refetchInterval: 300_000 })
  const { data: growth  } = useQuery({ queryKey: ['growth'],           queryFn: fetchGrowthData,       refetchInterval: 300_000 })
  const { data: topPosts} = useQuery({ queryKey: ['top-posts'],        queryFn: () => fetchTopPosts(5), refetchInterval: 300_000 })

  // Group growth by date for chart
  const chartData = growth
    ? Object.values(
        growth.reduce((acc, r) => {
          if (!acc[r.date]) acc[r.date] = { date: r.date, followers: 0 }
          acc[r.date].followers += r.followers
          return acc
        }, {})
      ).slice(-30)
    : []

  return (
    <div className="space-y-6">
      <div>
        <h1 className="section-title gradient-text">Analytics</h1>
        <p className="section-subtitle mt-1">Performance across all accounts and niches</p>
      </div>

      {/* Summary stats */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Posts Published"   value={summary?.total_posts_published ?? '—'}  icon={TrendingUp} />
        <StatCard label="Total Followers"   value={fmt(summary?.total_followers ?? 0)}       icon={Eye}        color="text-purple-400" />
        <StatCard label="Avg Engagement"    value={`${summary?.avg_engagement_rate ?? 0}%`}  icon={Heart}      color="text-pink-400" />
        <StatCard label="Best Post Likes"   value={summary?.top_post_likes ?? '—'}           icon={MessageCircle} color="text-amber-400" />
      </div>

      {/* Growth chart */}
      <div className="card">
        <div className="flex items-center justify-between mb-5">
          <div>
            <div className="section-title text-base">Follower Growth</div>
            <div className="section-subtitle text-xs mt-0.5">Last 30 days across all accounts</div>
          </div>
        </div>
        {chartData.length === 0 ? (
          <div className="h-48 flex items-center justify-center">
            <span className="text-slate-600 text-sm">No data yet — start posting to see growth</span>
          </div>
        ) : (
          <ResponsiveContainer width="100%" height={220}>
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#2a2a45" />
              <XAxis dataKey="date" tick={{ fill: '#64748b', fontSize: 11 }} tickLine={false} />
              <YAxis tick={{ fill: '#64748b', fontSize: 11 }} tickLine={false} axisLine={false} />
              <Tooltip content={<CustomTooltip />} />
              <Line
                type="monotone" dataKey="followers"
                stroke="#6272f8" strokeWidth={2.5}
                dot={false} activeDot={{ r: 5, fill: '#6272f8' }}
              />
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>

      {/* Top posts */}
      <div className="card">
        <div className="section-title text-base mb-4">Top Performing Posts</div>
        {!topPosts?.length ? (
          <div className="text-center py-8 text-slate-600 text-sm">No posts published yet</div>
        ) : (
          <div className="space-y-2">
            {topPosts.map((post, i) => (
              <div key={post.id}
                   className="flex items-center gap-3 p-3 rounded-xl bg-surface hover:bg-surface-hover transition-colors">
                <span className="text-lg font-bold text-slate-600 w-6 text-right">#{i+1}</span>
                <div className="w-10 h-14 rounded-lg bg-surface-hover overflow-hidden shrink-0">
                  {post.thumbnail_url ? (
                    <img src={post.thumbnail_url} alt="" className="w-full h-full object-cover" />
                  ) : <div className="w-full h-full bg-surface-border" />}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="text-xs text-slate-400">@{post.username} · {post.niche_name}</div>
                  <div className="flex items-center gap-3 mt-1">
                    <span className="flex items-center gap-1 text-xs text-pink-400">
                      <Heart size={11} /> {post.likes}
                    </span>
                    <span className="flex items-center gap-1 text-xs text-blue-400">
                      <MessageCircle size={11} /> {post.comments}
                    </span>
                    <span className="text-xs text-emerald-400 font-semibold ml-auto">
                      {post.engagement_rate.toFixed(1)}%
                    </span>
                  </div>
                </div>
                {post.post_url && (
                  <a href={post.post_url} target="_blank" rel="noreferrer"
                     className="text-brand-400 hover:text-brand-300 text-xs shrink-0">
                    View →
                  </a>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

function fmt(n) {
  if (n >= 1_000_000) return `${(n/1_000_000).toFixed(1)}M`
  if (n >= 1_000)     return `${(n/1_000).toFixed(1)}K`
  return String(n)
}
