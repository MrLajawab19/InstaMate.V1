import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Play, Square, History } from 'lucide-react'
import toast from 'react-hot-toast'
import { startRun, stopRun, fetchRunStatus, fetchRunHistory } from '../../api/client'

const STAGE_LABELS = {
  crawl:    '🕷  Crawling content',
  download: '⬇️  Downloading videos',
  edit:     '✂️  Editing videos',
  caption:  '✍️  Generating captions',
  post:     '📤  Posting to Instagram',
  done:     '✅  Complete',
}

export default function AutomationControl({ niches }) {
  const qc = useQueryClient()
  const [selected, setSelected] = useState([])

  const { data: activeRun } = useQuery({
    queryKey:       ['run-status'],
    queryFn:        fetchRunStatus,
    refetchInterval: 3_000,
  })

  const { data: history } = useQuery({
    queryKey: ['run-history'],
    queryFn:  fetchRunHistory,
  })

  const startMutation = useMutation({
    mutationFn: startRun,
    onSuccess:  () => { toast.success('Automation run started!'); qc.invalidateQueries(['run-status']) },
    onError:    (e) => toast.error(e.message),
  })

  const stopMutation = useMutation({
    mutationFn: stopRun,
    onSuccess:  () => { toast.success('Run stopped'); qc.invalidateQueries(['run-status']) },
    onError:    (e) => toast.error(e.message),
  })

  const toggleNiche = (id) =>
    setSelected(prev => prev.includes(id) ? prev.filter(x => x !== id) : [...prev, id])

  const isRunning = !!activeRun

  return (
    <div className="card border-brand-600/20">
      <div className="flex items-center gap-2 mb-4">
        <div className="w-6 h-6 rounded-lg bg-brand-600/20 flex items-center justify-center">
          <Play size={13} className="text-brand-400" />
        </div>
        <span className="text-sm font-semibold text-white">Run Automation</span>
      </div>

      {isRunning ? (
        /* ── Active run display ─────────────────────────────── */
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-brand-400 animate-pulse" />
              <span className="text-sm text-brand-300 font-medium">
                {STAGE_LABELS[activeRun.current_stage] ?? activeRun.current_stage}
              </span>
            </div>
            <button
              onClick={() => stopMutation.mutate()}
              disabled={stopMutation.isPending}
              className="btn-danger py-1 px-3 text-xs"
            >
              <Square size={11} /> Stop
            </button>
          </div>
          <div className="grid grid-cols-3 gap-2 text-center">
            {[
              ['Found',   activeRun.videos_found],
              ['Edited',  activeRun.videos_edited],
              ['Posted',  activeRun.posts_published],
            ].map(([lbl, val]) => (
              <div key={lbl} className="bg-surface rounded-xl p-2">
                <div className="text-lg font-bold text-white">{val}</div>
                <div className="text-[10px] text-slate-500">{lbl}</div>
              </div>
            ))}
          </div>
        </div>
      ) : (
        /* ── Niche selector ─────────────────────────────────── */
        <div className="space-y-3">
          <p className="text-xs text-slate-500">Select niches to include in this run:</p>
          <div className="flex flex-wrap gap-2">
            {niches.map(n => (
              <button
                key={n.id}
                onClick={() => toggleNiche(n.id)}
                className={`px-3 py-1.5 rounded-xl text-xs font-medium border transition-all
                  ${selected.includes(n.id)
                    ? 'bg-brand-600 border-brand-500 text-white'
                    : 'bg-surface border-surface-border text-slate-400 hover:border-brand-600/50'
                  }`}
              >
                {n.name}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-3">
            <button
              onClick={() => startMutation.mutate(
                selected.length > 0 ? selected : niches.map(n => n.id)
              )}
              disabled={startMutation.isPending}
              className="btn-primary"
            >
              <Play size={14} />
              {selected.length === 0
                ? 'Run All Niches'
                : `Run ${selected.length} Niche${selected.length > 1 ? 's' : ''}`}
            </button>

            {selected.length > 0 && (
              <button onClick={() => setSelected([])} className="btn-ghost text-xs">
                Clear
              </button>
            )}

            {history?.length > 0 && (
              <span className="text-xs text-slate-600 ml-auto flex items-center gap-1">
                <History size={11} />
                Last run: {history[0].status}
              </span>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
