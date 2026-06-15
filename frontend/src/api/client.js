import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  timeout: 30_000,
  headers: { 'Content-Type': 'application/json' },
})

// Global response interceptor — strips .data wrapper
api.interceptors.response.use(
  (res) => res.data,
  (err) => {
    const msg = err.response?.data?.detail || err.message || 'Unknown error'
    console.error(`[API] ${err.config?.method?.toUpperCase()} ${err.config?.url} → ${msg}`)
    return Promise.reject(new Error(msg))
  }
)

// ── System ────────────────────────────────────────────────────────
export const fetchHealth   = () => api.get('/system/health')
export const fetchStorage  = () => api.get('/system/storage')
export const toggleBot     = () => api.post('/system/automation/toggle')

// ── Accounts ──────────────────────────────────────────────────────
export const fetchAccounts      = ()             => api.get('/accounts')
export const fetchAccount       = (id)           => api.get(`/accounts/${id}`)
export const createAccount      = (data)         => api.post('/accounts', data)
export const updateAccount      = (id, data)     => api.put(`/accounts/${id}`, data)
export const deleteAccount      = (id)           => api.delete(`/accounts/${id}`)

// ── Niches ────────────────────────────────────────────────────────
export const fetchNiches        = ()             => api.get('/niches')

// ── Queue ─────────────────────────────────────────────────────────
export const fetchQueue         = ()             => api.get('/queue')
export const cancelPost         = (id)           => api.delete(`/queue/${id}`)

// ── Analytics ─────────────────────────────────────────────────────
export const fetchAnalyticsSummary = ()          => api.get('/analytics/summary')
export const fetchGrowthData       = ()          => api.get('/analytics/growth')
export const fetchTopPosts         = (limit=10)  => api.get(`/analytics/top-posts?limit=${limit}`)

// ── Errors ────────────────────────────────────────────────────────
export const fetchErrors        = (resolved=false) => api.get(`/errors?resolved=${resolved}`)
export const resolveError       = (id)           => api.post(`/errors/${id}/resolve`)

// ── Settings ──────────────────────────────────────────────────────
export const fetchSettings      = ()             => api.get('/settings')
export const updateSetting      = (key, value)   => api.put(`/settings/${key}`, { value })

// ── Automation (Module 12) ────────────────────────────────────────
export const startRun           = (nicheIds)     => api.post('/automation/start', { niche_ids: nicheIds })
export const stopRun            = ()             => api.post('/automation/stop')
export const fetchRunStatus     = ()             => api.get('/automation/status')
export const fetchRunHistory    = ()             => api.get('/automation/history')
export const setAutomationMode  = (mode)         => api.put('/settings/AUTOMATION_MODE', { value: mode })

// ── Submissions (Module 10) ───────────────────────────────────────
export const submitReel         = (data)         => api.post('/submissions', data)
export const fetchSubmissions   = ()             => api.get('/submissions')
