import React, { useEffect, useState } from 'react'
import { ArrowLeft, BookOpen, KeyRound, Lock, Mail, ShieldCheck, UserCheck } from 'lucide-react'
import { apiFetch, saveSession } from '../lib/api'

export default function LoginPage({ onSuccess, onBackHome }) {
  const [email, setEmail] = useState('owner@receiptbooks.ai')
  const [password, setPassword] = useState('Demo@2026')
  const [demoAccounts, setDemoAccounts] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    fetch('/api/auth/demo-accounts')
      .then((r) => (r.ok ? r.json() : []))
      .then(setDemoAccounts)
      .catch(() => {})
  }, [])

  async function handleLogin(e) {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const session = await apiFetch('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email, password }),
      })
      saveSession(session)
      onSuccess(session)
    } catch (err) {
      setError(err.message || 'Sign in failed')
    } finally {
      setLoading(false)
    }
  }

  function fillAndLogin(acc) {
    setEmail(acc.email)
    setPassword(acc.password)
  }

  return (
    <div className="min-h-screen bg-slate-50 flex">
      {/* Left Brand Panel */}
      <div className="hidden lg:flex lg:w-1/2 bg-gradient-to-br from-[#0B2545] via-[#10325E] to-[#0E4D64] text-white p-12 flex-col justify-between">
        <div>
          <button
            onClick={onBackHome}
            className="inline-flex items-center gap-2 text-sm text-slate-300 hover:text-white transition cursor-pointer"
          >
            <ArrowLeft className="w-4 h-4" /> Back to Home
          </button>
          <div className="mt-12 flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#13A89E] text-white flex items-center justify-center">
              <BookOpen className="w-5 h-5" />
            </div>
            <span className="text-2xl font-bold tracking-tight">ReceiptBooks AI</span>
          </div>
          <h2 className="mt-8 text-3xl font-extrabold leading-snug">
            Verify every rupee before it enters your general ledger.
          </h2>
          <p className="mt-4 text-slate-300 leading-relaxed max-w-md">
            Sign in to access your workspace, run automated reconciliation, inspect financial statements,
            and query your books in plain English.
          </p>
        </div>
        <div className="bg-white/10 border border-white/15 rounded-xl p-4 text-xs text-slate-200 flex items-center gap-3">
          <ShieldCheck className="w-5 h-5 text-[#5EEAD4] shrink-0" />
          <span>Protected by deterministic accounting rules (V1–V9) and a SHA-256 tamper-evident audit chain.</span>
        </div>
      </div>

      {/* Right Sign-In Form */}
      <div className="flex-1 flex items-center justify-center p-6 sm:p-12">
        <div className="w-full max-w-md">
          <button
            onClick={onBackHome}
            className="lg:hidden inline-flex items-center gap-1.5 text-sm text-slate-500 hover:text-[#0B2545] mb-6 cursor-pointer"
          >
            <ArrowLeft className="w-4 h-4" /> Back to Home
          </button>

          <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-8">
            <h1 className="text-2xl font-bold text-[#0B2545]">Sign in to your workspace</h1>
            <p className="text-sm text-slate-500 mt-1">Enter your credentials or use a demo account below.</p>

            {error && (
              <div className="mt-4 p-3 rounded-lg bg-red-50 border border-red-200 text-red-700 text-sm">
                {error}
              </div>
            )}

            <form onSubmit={handleLogin} className="mt-6 space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
                  Email Address
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full pl-10 pr-3.5 py-2.5 text-sm border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-[#13A89E]"
                    placeholder="owner@receiptbooks.ai"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5">
                  Password
                </label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-3" />
                  <input
                    type="password"
                    required
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full pl-10 pr-3.5 py-2.5 text-sm border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-[#13A89E]"
                    placeholder="••••••••"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 rounded-xl bg-[#13A89E] hover:bg-[#0E8A82] disabled:opacity-60 text-white font-semibold text-sm shadow-sm transition cursor-pointer"
              >
                {loading ? 'Signing in...' : 'Sign In'}
              </button>
            </form>

            {/* Demo Credentials Box */}
            <div className="mt-6 pt-6 border-t border-slate-200">
              <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-500 mb-3">
                <KeyRound className="w-3.5 h-3.5 text-[#13A89E]" /> Demo Credentials (Click to Fill)
              </div>
              <div className="space-y-2">
                {(demoAccounts.length > 0
                  ? demoAccounts
                  : [
                      { email: 'owner@receiptbooks.ai', password: 'Demo@2026', name: 'Gokul R', role: 'Owner' },
                      { email: 'cfo@receiptbooks.ai', password: 'Books@2026', name: 'Sairam S', role: 'Accountant' },
                    ]
                ).map((acc) => (
                  <button
                    key={acc.email}
                    type="button"
                    onClick={() => fillAndLogin(acc)}
                    className="w-full text-left p-3 rounded-xl border border-slate-200 hover:border-[#13A89E] hover:bg-teal-50/40 transition flex items-center justify-between cursor-pointer"
                  >
                    <div>
                      <div className="text-xs font-bold text-[#0B2545] flex items-center gap-1.5">
                        <UserCheck className="w-3.5 h-3.5 text-[#13A89E]" />
                        {acc.name} · <span className="text-[#13A89E]">{acc.role}</span>
                      </div>
                      <div className="text-xs text-slate-500 font-mono mt-0.5">
                        {acc.email} / {acc.password}
                      </div>
                    </div>
                    <span className="text-[11px] font-semibold text-[#13A89E]">Fill</span>
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
