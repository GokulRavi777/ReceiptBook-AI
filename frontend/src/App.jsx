import React, { useEffect, useState } from 'react'
import { apiFetch, clearSession, getStoredUser, getToken } from './lib/api'
import HomePage from './pages/HomePage'
import LoginPage from './pages/LoginPage'
import AppShell from './components/AppShell'
import CommandCenterView from './views/CommandCenterView'
import CaptureAndPostView from './views/CaptureAndPostView'
import ApprovalQueueView from './views/ApprovalQueueView'
import LedgerAndTrialBalanceView from './views/LedgerAndTrialBalanceView'
import ReconciliationView from './views/ReconciliationView'
import StatementsAndRatiosView from './views/StatementsAndRatiosView'
import InsightsView from './views/InsightsView'
import ForecastAndWhatIfView from './views/ForecastAndWhatIfView'
import AskYourBooksView from './views/AskYourBooksView'
import PeriodCloseAndAuditView from './views/PeriodCloseAndAuditView'
import EvaluationView from './views/EvaluationView'
import BusinessCaseView from './views/BusinessCaseView'
import SettingsView from './views/SettingsView'

export default function App() {
  const [route, setRoute] = useState(() => (getToken() ? 'app' : 'home'))
  const [user, setUser] = useState(() => getStoredUser())
  const [activeTab, setActiveTab] = useState('command-center')
  const [meta, setMeta] = useState(null)

  async function loadMeta() {
    try {
      const m = await apiFetch('/api/meta')
      setMeta(m)
    } catch {
      // handled by unauthorized listener
    }
  }

  useEffect(() => {
    if (route === 'app' && getToken()) {
      loadMeta()
    }
    const onUnauth = () => {
      setUser(null)
      setRoute('login')
    }
    window.addEventListener('rb:unauthorized', onUnauth)
    return () => window.removeEventListener('rb:unauthorized', onUnauth)
  }, [route])

  function handleLoginSuccess(session) {
    setUser(session)
    setRoute('app')
    loadMeta()
  }

  function handleLogout() {
    clearSession()
    setUser(null)
    setMeta(null)
    setRoute('home')
  }

  if (route === 'home') {
    return (
      <HomePage
        onGoLogin={() => {
          if (getToken()) {
            setRoute('app')
          } else {
            setRoute('login')
          }
        }}
      />
    )
  }

  if (route === 'login') {
    return <LoginPage onSuccess={handleLoginSuccess} onBackHome={() => setRoute('home')} />
  }

  const coa = meta?.coa || []

  function renderView() {
    switch (activeTab) {
      case 'command-center':
        return <CommandCenterView />
      case 'capture':
        return <CaptureAndPostView />
      case 'approval':
        return <ApprovalQueueView coa={coa} />
      case 'ledger':
        return <LedgerAndTrialBalanceView coa={coa} />
      case 'reconcile':
        return <ReconciliationView />
      case 'statements':
        return <StatementsAndRatiosView />
      case 'insights':
        return <InsightsView />
      case 'forecast':
        return <ForecastAndWhatIfView />
      case 'ask':
        return <AskYourBooksView />
      case 'close':
        return <PeriodCloseAndAuditView />
      case 'evaluation':
        return <EvaluationView />
      case 'business-case':
        return <BusinessCaseView />
      case 'settings':
        return <SettingsView onMetaUpdated={loadMeta} />
      default:
        return <CommandCenterView />
    }
  }

  return (
    <AppShell
      activeTab={activeTab}
      onSelectTab={setActiveTab}
      user={user}
      meta={meta}
      onLogout={handleLogout}
      onGoHome={() => setRoute('home')}
    >
      {renderView()}
    </AppShell>
  )
}
