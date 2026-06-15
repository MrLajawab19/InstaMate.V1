import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Send, Link } from 'lucide-react'
import toast from 'react-hot-toast'
import { submitReel } from '../../api/client'

export default function SubmitReel({ niches }) {
  const qc = useQueryClient()
  const [url,      setUrl]      = useState('')
  const [nicheId,  setNicheId]  = useState('')
  const [purpose,  setPurpose]  = useState('upgrade')

  const mutation = useMutation({
    mutationFn: submitReel,
    onSuccess:  () => {
      toast.success('Reel submitted for processing!')
      setUrl(''); setNicheId(''); setPurpose('upgrade')
      qc.invalidateQueries(['submissions'])
    },
    onError: (e) => toast.error(e.message),
  })

  const handleSubmit = (e) => {
    e.preventDefault()
    if (!url.trim() || !nicheId) return
    mutation.mutate({ url: url.trim(), niche_id: parseInt(nicheId), purpose })
  }

  return (
    <div className="card border-brand-600/30">
      <div className="flex items-center gap-2 mb-4">
        <div className="w-6 h-6 rounded-lg bg-brand-600/20 flex items-center justify-center">
          <Link size={13} className="text-brand-400" />
        </div>
        <span className="text-sm font-semibold text-white">Submit a Reel</span>
        <span className="text-xs text-slate-500 ml-1">— learn or upgrade existing content</span>
      </div>

      <form onSubmit={handleSubmit} className="flex flex-col sm:flex-row gap-3">
        <div className="flex-1">
          <input
            className="input text-xs"
            placeholder="Paste YouTube / TikTok / Instagram / Twitter URL…"
            value={url}
            onChange={e => setUrl(e.target.value)}
          />
        </div>

        <select
          className="input text-xs w-40 shrink-0"
          value={nicheId}
          onChange={e => setNicheId(e.target.value)}
        >
          <option value="">Select Niche</option>
          {niches.map(n => (
            <option key={n.id} value={n.id}>{n.name}</option>
          ))}
        </select>

        <select
          className="input text-xs w-40 shrink-0"
          value={purpose}
          onChange={e => setPurpose(e.target.value)}
        >
          <option value="learn">Learn Style Only</option>
          <option value="upgrade">Create Upgraded Version</option>
          <option value="both">Both</option>
        </select>

        <button
          type="submit"
          className="btn-primary shrink-0"
          disabled={mutation.isPending || !url || !nicheId}
        >
          <Send size={14} />
          {mutation.isPending ? 'Submitting…' : 'Submit'}
        </button>
      </form>
    </div>
  )
}
