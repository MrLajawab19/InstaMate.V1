import { useQuery } from '@tanstack/react-query'
import { ArrowRight, CheckCircle2, Clock, Download, Edit3, Upload, AlertCircle } from 'lucide-react'

const STAGES = [
  { key: 'discovered',  label: 'Discovered',  icon: Clock,        color: 'text-slate-400',  bg: 'bg-slate-500/10',  border: 'border-slate-500/20'  },
  { key: 'downloaded',  label: 'Downloaded',  icon: Download,     color: 'text-blue-400',   bg: 'bg-blue-500/10',   border: 'border-blue-500/20'   },
  { key: 'edited',      label: 'Edited',      icon: Edit3,        color: 'text-purple-400', bg: 'bg-purple-500/10', border: 'border-purple-500/20' },
  { key: 'queued',      label: 'Queued',      icon: Upload,       color: 'text-amber-400',  bg: 'bg-amber-500/10',  border: 'border-amber-500/20'  },
  { key: 'posted',      label: 'Posted',      icon: CheckCircle2, color: 'text-emerald-400',bg: 'bg-emerald-500/10',border: 'border-emerald-500/20'},
  { key: 'failed',      label: 'Failed',      icon: AlertCircle,  color: 'text-red-400',    bg: 'bg-red-500/10',    border: 'border-red-500/20'    },
]

async function fetchPipelineSummary() {
  const res = await fetch('/api/crawler/pipeline-summary')
  return res.json()
}

export default function PipelineSummary() {
  const { data: counts } = useQuery({
    queryKey:       ['pipeline-summary'],
    queryFn:        fetchPipelineSummary,
    refetchInterval: 30_000,
  })

  return (
    <div className="card">
      <div className="text-sm font-semibold text-white mb-4 flex items-center gap-2">
        <span>🔄</span> Content Pipeline
      </div>

      <div className="flex items-center gap-1 flex-wrap">
        {STAGES.map((stage, i) => {
          const Icon  = stage.icon
          const count = counts?.[stage.key] ?? 0
          return (
            <div key={stage.key} className="flex items-center gap-1">
              <div className={`flex flex-col items-center px-3 py-2.5 rounded-xl border
                              ${stage.bg} ${stage.border} min-w-[64px]`}>
                <Icon size={14} className={stage.color} />
                <div className={`text-lg font-bold mt-1 tabular-nums ${count > 0 ? stage.color : 'text-slate-600'}`}>
                  {count}
                </div>
                <div className="text-[10px] text-slate-500 mt-0.5">{stage.label}</div>
              </div>
              {i < STAGES.length - 1 && (
                <ArrowRight size={12} className="text-slate-600 shrink-0" />
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
