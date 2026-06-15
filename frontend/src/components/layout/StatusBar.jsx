import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Play, Square, HardDrive, Clock } from 'lucide-react'
import toast from 'react-hot-toast'
import { fetchRunStatus, stopRun } from '../../api/client'
import useBotStore from '../../store/botStore'

export default function StatusBar() {
  const qc = useQueryClient()
  const { storage, botRunning } = useBotStore()

  const { data: run } = useQuery({
    queryKey:       ['run-status'],
    queryFn:        fetchRunStatus,
    refetchInterval: 5_000,
  })

  const stopMutation = useMutation({
    mutationFn: stopRun,
    onSuccess:  () => { toast.success('Run stopped'); qc.invalidateQueries(['run-status']) },
    onError:    (e) => toast.error(e.message),
  })

  const diskPct = storage?.used_pct ?? 0
  const diskColor = diskPct > 90 ? 'bg-red-500'
                  : diskPct > 70 ? 'bg-amber-500'
                  : 'bg-emerald-500'

  return (
    <footer className="border-t border-surface-border bg-surface-card px-6 py-2.5 flex items-center gap-6 text-xs text-slate-400 shrink-0">

      {/* Run progress */}
      {run ? (
        <div className="flex items-center gap-3 flex-1">
          <span className="flex items-center gap-1.5 text-brand-400 font-medium">
            <Play size={12} className="animate-pulse" />
            Running · {run.current_stage}
          </span>
          <span className="text-slate-600">|</span>
          <span>{run.videos_found} found</span>
          <span className="text-slate-600">·</span>
          <span>{run.videos_edited} edited</span>
          <span className="text-slate-600">·</span>
          <span>{run.posts_published} posted</span>
          <button
            onClick={() => stopMutation.mutate()}
            disabled={stopMutation.isPending}
            className="ml-2 btn-danger py-1 px-2 text-[11px]"
          >
            <Square size={10} /> Stop
          </button>
        </div>
      ) : (
        <div className="flex items-center gap-1.5 flex-1">
          <Clock size={12} />
          <span>{botRunning ? 'Scheduled mode active' : 'Bot paused'}</span>
        </div>
      )}

      {/* Disk usage */}
      <div className="flex items-center gap-2">
        <HardDrive size={12} />
        <div className="w-20 h-1.5 rounded-full bg-surface-hover overflow-hidden">
          <div
            className={`h-full rounded-full transition-all ${diskColor}`}
            style={{ width: `${Math.min(diskPct, 100)}%` }}
          />
        </div>
        <span>
          {storage?.free_gb != null
            ? `${storage.free_gb.toFixed(1)} GB free`
            : '— GB free'}
        </span>
      </div>

      {/* Version */}
      <span className="text-slate-600 text-[10px]">InstaMate v1.0.0</span>
    </footer>
  )
}
