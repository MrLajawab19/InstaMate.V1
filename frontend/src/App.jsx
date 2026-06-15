import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { useQuery }   from '@tanstack/react-query'
import { useEffect }  from 'react'

import Sidebar         from './components/layout/Sidebar'
import StatusBar       from './components/layout/StatusBar'
import AccountCards    from './components/accounts/AccountCards'
import ContentQueue    from './components/queue/ContentQueue'
import Analytics       from './components/analytics/Analytics'
import ErrorLogs       from './components/errors/ErrorLogs'
import Settings        from './components/settings/Settings'

import { fetchHealth, fetchAccounts, fetchErrors } from './api/client'
import useBotStore from './store/botStore'

export default function App() {
  const { setHealth, setAccounts, setUnreadErrors } = useBotStore()

  // Global health poll — every 30 seconds
  useQuery({
    queryKey: ['health'],
    queryFn:  fetchHealth,
    refetchInterval: 30_000,
    onSuccess: setHealth,
  })

  // Accounts poll — every 60 seconds
  useQuery({
    queryKey: ['accounts'],
    queryFn:  fetchAccounts,
    refetchInterval: 60_000,
    onSuccess: setAccounts,
  })

  // Unread errors count — every 60 seconds
  useQuery({
    queryKey: ['errors-count'],
    queryFn:  () => fetchErrors(false),
    refetchInterval: 60_000,
    onSuccess: (errors) => setUnreadErrors(errors?.length ?? 0),
  })

  return (
    <BrowserRouter>
      <div className="flex h-screen overflow-hidden bg-surface">
        {/* Sidebar */}
        <Sidebar />

        {/* Main content */}
        <div className="flex flex-col flex-1 overflow-hidden">
          <div className="flex-1 overflow-y-auto p-6 animate-fade-in">
            <Routes>
              <Route path="/"          element={<Navigate to="/accounts" replace />} />
              <Route path="/accounts"  element={<AccountCards />} />
              <Route path="/queue"     element={<ContentQueue />} />
              <Route path="/analytics" element={<Analytics />} />
              <Route path="/errors"    element={<ErrorLogs />} />
              <Route path="/settings"  element={<Settings />} />
            </Routes>
          </div>

          {/* Bottom status bar */}
          <StatusBar />
        </div>
      </div>
    </BrowserRouter>
  )
}
