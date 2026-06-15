import React, { useState } from 'react'
import { Trash2, Clock, Video, Play, CheckCircle2, RefreshCw } from 'lucide-react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { fetchQueue, cancelPost, fetchNiches } from '../../api/client'
import SubmitReel from './SubmitReel'
import AutomationControl from '../shared/AutomationControl'
import PipelineSummary from '../shared/PipelineSummary'

// ── Crawl Control Panel ───────────────────────────────────────────
function CrawlControl({ niches }) {
  const qc = useQueryClient()
  const [selectedNiche, setSelectedNiche] = useState('')

  const crawlMutation = useMutation({
    mutationFn: (nicheSlug) =>
      fetch('/api/crawler/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ niche_slug: nicheSlug || null }),
      }).then(r => r.json()),
    onSuccess: () => {
      toast.success('Crawl started in background!')
      setTimeout(() => qc.invalidateQueries(['pipeline-summary']), 5000)
    },
    onError: (e) => toast.error(e.message),
  })

  const downloadMutation = useMutation({
    mutationFn: (nicheSlug) =>
      fetch('/api/crawler/download', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ niche_slug: nicheSlug || null, limit: 10 }),
      }).then(r => r.json()),
    onSuccess: () => {
      toast.success('Download batch started!')
      setTimeout(() => qc.invalidateQueries(['pipeline-summary']), 3000)
    },
    onError: (e) => toast.error(e.message),
  })

  return (
    <div className="card border-slate-700/50">
      <div className="flex items-center gap-2 mb-4">
        <div className="w-6 h-6 rounded-lg bg-slate-700 flex items-center justify-center">
          <RefreshCw size={13} className="text-slate-300" />
        </div>
        <span className="text-sm font-semibold text-white">Manual Crawl Controls</span>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <select
          className="input text-xs w-44"
          value={selectedNiche}
          onChange={e => setSelectedNiche(e.target.value)}
        >
          <option value="">All Niches</option>
          {niches.map(n => (
            <option key={n.id} value={n.slug}>{n.name}</option>
          ))}
        </select>

        <button
          onClick={() => crawlMutation.mutate(selectedNiche)}
          disabled={crawlMutation.isPending}
          className="btn-ghost text-xs"
        >
          <RefreshCw size={13} className={crawlMutation.isPending ? 'animate-spin' : ''} />
          {crawlMutation.isPending ? 'Crawling…' : 'Discover Content'}
        </button>

        <button
          onClick={() => downloadMutation.mutate(selectedNiche)}
          disabled={downloadMutation.isPending}
          className="btn-ghost text-xs"
        >
          <Play size={13} className={downloadMutation.isPending ? 'animate-pulse' : ''} />
          {downloadMutation.isPending ? 'Downloading…' : 'Download Videos'}
        </button>
      </div>
    </div>
  )
}

function QueueItem({ post, onCancel }) {
  return (
    <div className="card flex items-start gap-4 animate-slide-up">
      {/* Thumbnail */}
      <div className="w-16 h-24 rounded-xl bg-surface-hover shrink-0 overflow-hidden">
        {post.thumbnail_url ? (
          <img src={post.thumbnail_url} alt="thumb"
               className="w-full h-full object-cover" />
        ) : (
          <div className="w-full h-full flex items-center justify-center">
            <Video size={20} className="text-slate-600" />
          </div>
        )}
      </div>

      {/* Info */}
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 mb-1">
          <span className="badge-blue text-[11px]">{post.niche_name}</span>
          <span className="text-slate-500 text-[11px]">@{post.username}</span>
          {post.duration_sec && (
            <span className="ml-auto text-[11px] text-slate-500">{post.duration_sec}s</span>
          )}
        </div>

        <p className="text-sm text-slate-300 line-clamp-2 mb-2">{post.caption}</p>

        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
            <Clock size={11} />
            {new Date(post.scheduled_at).toLocaleString()}
          </div>
          <span className={`badge text-[10px] ${post.status === 'queued' ? 'badge-blue' : 'badge-yellow'}`}>
            {post.status}
          </span>
        </div>
      </div>

      {/* Actions */}
      <div className="flex flex-col gap-2 shrink-0">
        <button
          onClick={() => onCancel(post.id)}
          className="btn-danger py-1 px-2 text-[11px]"
          title="Remove from queue"
        >
          <Trash2 size={12} />
        </button>
      </div>
    </div>
  )
}

export default function ContentQueue() {
  const qc = useQueryClient()

  const { data: queue, isLoading } = useQuery({
    queryKey:       ['queue'],
    queryFn:        fetchQueue,
    refetchInterval: 60_000,
  })

  const { data: niches } = useQuery({ queryKey: ['niches'], queryFn: fetchNiches })

  const cancelMutation = useMutation({
    mutationFn: cancelPost,
    onSuccess:  () => { toast.success('Post cancelled'); qc.invalidateQueries(['queue']) },
    onError:    (e) => toast.error(e.message),
  })

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="section-title gradient-text">Content Queue</h1>
        <p className="section-subtitle mt-1">
          {queue?.length ?? 0} posts scheduled
        </p>
      </div>

      {/* Pipeline Summary */}
      <PipelineSummary />

      {/* Crawl Controls */}
      <CrawlControl niches={niches ?? []} />

      {/* Submit a Reel (Module 10) */}
      <SubmitReel niches={niches ?? []} />

      {/* Queue list */}
      <div>
        <div className="flex items-center justify-between mb-3">
          <span className="text-sm font-medium text-slate-300">Upcoming Posts</span>
          {queue?.length > 0 && (
            <span className="badge-blue text-[11px]">{queue.length} queued</span>
          )}
        </div>

        {isLoading ? (
          <div className="space-y-3">
            {[...Array(3)].map((_, i) => <div key={i} className="h-24 skeleton rounded-2xl" />)}
          </div>
        ) : queue?.length === 0 ? (
          <div className="card text-center py-12">
            <CheckCircle2 size={40} className="mx-auto text-emerald-500/40 mb-3" />
            <div className="text-slate-400 font-medium">Queue is empty</div>
            <div className="text-slate-600 text-sm mt-1">
              Run automation to discover and schedule new content
            </div>
          </div>
        ) : (
          <div className="space-y-3">
            {queue.map(post => (
              <QueueItem
                key={post.id}
                post={post}
                onCancel={(id) => cancelMutation.mutate(id)}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
