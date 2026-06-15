import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Save, ToggleLeft, ToggleRight } from 'lucide-react'
import { useState, useEffect } from 'react'
import toast from 'react-hot-toast'
import { fetchSettings, updateSetting, fetchNiches } from '../../api/client'

function SettingRow({ label, description, settingKey, value, onSave, type = 'text' }) {
  const [local, setLocal] = useState(value ?? '')
  useEffect(() => setLocal(value ?? ''), [value])

  const changed = local !== (value ?? '')

  if (type === 'toggle') {
    const isOn = local === '1'
    return (
      <div className="flex items-center justify-between py-3 border-b border-surface-border last:border-0">
        <div>
          <div className="text-sm font-medium text-white">{label}</div>
          <div className="text-xs text-slate-500 mt-0.5">{description}</div>
        </div>
        <button
          onClick={() => { const nv = isOn ? '0' : '1'; setLocal(nv); onSave(settingKey, nv) }}
          className={`p-1 rounded-lg transition-colors ${isOn ? 'text-emerald-400' : 'text-slate-600'}`}
        >
          {isOn ? <ToggleRight size={28} /> : <ToggleLeft size={28} />}
        </button>
      </div>
    )
  }

  return (
    <div className="flex items-center gap-3 py-3 border-b border-surface-border last:border-0">
      <div className="flex-1">
        <div className="text-sm font-medium text-white">{label}</div>
        <div className="text-xs text-slate-500 mt-0.5">{description}</div>
      </div>
      <input
        className="input text-xs w-32 text-right"
        value={local}
        onChange={e => setLocal(e.target.value)}
      />
      {changed && (
        <button
          onClick={() => onSave(settingKey, local)}
          className="btn-primary py-1 px-2 text-[11px]"
        >
          <Save size={11} /> Save
        </button>
      )}
    </div>
  )
}

export default function Settings() {
  const qc = useQueryClient()

  const { data: settings } = useQuery({ queryKey: ['settings'], queryFn: fetchSettings })
  const { data: niches   } = useQuery({ queryKey: ['niches'],   queryFn: fetchNiches   })

  const saveMutation = useMutation({
    mutationFn: ({ key, value }) => updateSetting(key, value),
    onSuccess:  (_, { key }) => { toast.success(`${key} saved`); qc.invalidateQueries(['settings']) },
    onError:    (e) => toast.error(e.message),
  })

  const s = settings ?? {}
  const onSave = (key, value) => saveMutation.mutate({ key, value })

  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h1 className="section-title gradient-text">Settings</h1>
        <p className="section-subtitle mt-1">Configure automation behavior and system parameters</p>
      </div>

      {/* Automation */}
      <div className="card">
        <div className="text-sm font-semibold text-white mb-3">🤖 Automation</div>
        <SettingRow key="AUTOMATION_ENABLED"
          label="Automation Enabled"
          description="Master switch — disabling pauses all scheduled jobs"
          settingKey="AUTOMATION_ENABLED"
          value={s.AUTOMATION_ENABLED} onSave={onSave} type="toggle" />
        <SettingRow key="AUDIO_EXTRACTION_ENABLED"
          label="Audio Extraction (Module 11)"
          description="Extract and build a personal sound library from videos"
          settingKey="AUDIO_EXTRACTION_ENABLED"
          value={s.AUDIO_EXTRACTION_ENABLED} onSave={onSave} type="toggle" />
        <SettingRow
          label="Automation Mode"
          description="'manual' = run on demand | 'scheduled' = run 24/7"
          settingKey="AUTOMATION_MODE"
          value={s.AUTOMATION_MODE} onSave={onSave} />
      </div>

      {/* Safety limits */}
      <div className="card">
        <div className="text-sm font-semibold text-white mb-3">🛡️ Safety Limits</div>
        <SettingRow label="Max Upload Retries"        description="Retry attempts before marking post as failed"          settingKey="MAX_RETRIES_UPLOAD"         value={s.MAX_RETRIES_UPLOAD}         onSave={onSave} />
        <SettingRow label="Action Block Cooldown (h)" description="Hours to pause account after Instagram action block"   settingKey="ACTION_BLOCK_COOLDOWN_HOURS" value={s.ACTION_BLOCK_COOLDOWN_HOURS} onSave={onSave} />
        <SettingRow label="Claude Daily Budget ($)"   description="Maximum USD to spend on Claude API per day"            settingKey="CLAUDE_DAILY_BUDGET_USD"     value={s.CLAUDE_DAILY_BUDGET_USD}     onSave={onSave} />
        <SettingRow label="Max Videos per Crawl"      description="Maximum videos to download per niche per cycle"        settingKey="CRAWL_MAX_VIDEOS_PER_CYCLE"  value={s.CRAWL_MAX_VIDEOS_PER_CYCLE}  onSave={onSave} />
      </div>

      {/* Storage */}
      <div className="card">
        <div className="text-sm font-semibold text-white mb-3">💾 Storage & Logs</div>
        <SettingRow label="Disk Warning (GB)"    description="Show warning when free disk falls below this"  settingKey="DISK_WARNING_GB"     value={s.DISK_WARNING_GB}     onSave={onSave} />
        <SettingRow label="Disk Critical (GB)"   description="Pause downloads when free disk below this"    settingKey="DISK_CRITICAL_GB"    value={s.DISK_CRITICAL_GB}    onSave={onSave} />
        <SettingRow label="Log Retention (days)" description="Rolling delete for log files"                 settingKey="LOG_RETENTION_DAYS"  value={s.LOG_RETENTION_DAYS}  onSave={onSave} />
        <SettingRow label="Error Retention (days)" description="Purge resolved error records after this"  settingKey="ERROR_RETENTION_DAYS" value={s.ERROR_RETENTION_DAYS} onSave={onSave} />
      </div>

      {/* Niches */}
      <div className="card">
        <div className="text-sm font-semibold text-white mb-3">🎯 Active Niches</div>
        <div className="space-y-2">
          {niches?.map(n => (
            <div key={n.id} className="flex items-center justify-between py-2 border-b border-surface-border last:border-0">
              <div>
                <span className="text-sm text-white">{n.name}</span>
                <span className="text-xs text-slate-500 ml-2">{n.posting_times?.join(' · ')}</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="badge-gray text-[10px]">{n.music_mood}</span>
                <span className={n.is_active ? 'badge-green text-[10px]' : 'badge-red text-[10px]'}>
                  {n.is_active ? 'Active' : 'Paused'}
                </span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
