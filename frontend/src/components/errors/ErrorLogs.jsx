import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, CheckCircle2, RefreshCw } from 'lucide-react'
import toast from 'react-hot-toast'
import { fetchErrors, resolveError } from '../../api/client'

const SEVERITY = {
  critical: 'badge-red',
  error:    'badge-red',
  warning:  'badge-yellow',
  info:     'badge-blue',
}

const MODULE_EMOJI = {
  crawler:    '🕷',
  downloader: '⬇️',
  editor:     '✂️',
  captioner:  '✍️',
  poster:     '📤',
  scheduler:  '⏰',
  storage:    '💾',
  analytics:  '📊',
}

export default function ErrorLogs() {
  const qc = useQueryClient()

  const { data: errors, isLoading } = useQuery({
    queryKey:       ['errors'],
    queryFn:        () => fetchErrors(false),
    refetchInterval: 60_000,
  })

  const resolveMutation = useMutation({
    mutationFn: resolveError,
    onSuccess:  () => { toast.success('Error resolved'); qc.invalidateQueries(['errors']) },
    onError:    (e) => toast.error(e.message),
  })

  return (
    <div className="space-y-6">
      <div>
        <h1 className="section-title gradient-text">Error Logs</h1>
        <p className="section-subtitle mt-1">
          {errors?.length ?? 0} unresolved issues
        </p>
      </div>

      {isLoading ? (
        <div className="space-y-2">
          {[...Array(4)].map((_, i) => <div key={i} className="h-16 skeleton rounded-2xl" />)}
        </div>
      ) : errors?.length === 0 ? (
        <div className="card text-center py-16">
          <CheckCircle2 size={48} className="mx-auto text-emerald-500/40 mb-3" />
          <div className="text-slate-400 font-medium">No errors — everything running smoothly!</div>
        </div>
      ) : (
        <div className="space-y-2">
          {errors.map(err => (
            <div key={err.id}
                 className="card flex items-start gap-4 hover:border-surface-hover transition-colors">
              <div className="text-xl shrink-0 mt-0.5">
                {MODULE_EMOJI[err.module] ?? '⚠️'}
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 mb-1 flex-wrap">
                  <span className={SEVERITY[err.severity] || 'badge-gray'}>
                    {err.severity}
                  </span>
                  <span className="badge-gray text-[10px]">{err.module}</span>
                  <span className="badge-gray text-[10px]">{err.error_type}</span>
                  <span className="text-[10px] text-slate-600 ml-auto">
                    {new Date(err.created_at).toLocaleString()}
                  </span>
                </div>
                <p className="text-sm text-slate-300 break-words">{err.error_message}</p>
              </div>
              <button
                onClick={() => resolveMutation.mutate(err.id)}
                disabled={resolveMutation.isPending}
                className="btn-success py-1 px-2 text-[11px] shrink-0"
                title="Mark as resolved"
              >
                <CheckCircle2 size={12} /> Resolve
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
