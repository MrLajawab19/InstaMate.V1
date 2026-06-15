import { create } from 'zustand'

const useBotStore = create((set) => ({
  // ── Bot state ────────────────────────────────────────────────
  botRunning:       true,
  automationMode:   'manual',   // 'manual' | 'scheduled'
  lastPostAt:       null,

  // ── Storage ──────────────────────────────────────────────────
  storage: {
    free_gb:   null,
    used_gb:   null,
    total_gb:  null,
    used_pct:  null,
    level:     'OK',
  },

  // ── Accounts ─────────────────────────────────────────────────
  accounts:     [],
  accountsById: {},

  // ── Notifications ─────────────────────────────────────────────
  unreadErrors: 0,
  queueCount:   0,

  // ── Current run (Module 12) ───────────────────────────────────
  activeRun: null,

  // ── Actions ──────────────────────────────────────────────────
  setHealth:  (health) => set({
    botRunning:     health.automation_enabled,
    automationMode: health.automation_mode,
    storage:        health.storage,
  }),

  setAccounts: (accounts) => set({
    accounts,
    accountsById: Object.fromEntries(accounts.map(a => [a.id, a])),
  }),

  setUnreadErrors: (count) => set({ unreadErrors: count }),
  setQueueCount:   (count) => set({ queueCount: count }),
  setActiveRun:    (run)   => set({ activeRun: run }),
  setBotRunning:   (val)   => set({ botRunning: val }),
}))

export default useBotStore
