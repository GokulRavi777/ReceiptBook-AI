import React, { useEffect, useState } from 'react'
import { Play, RefreshCw } from 'lucide-react'
import { apiFetch } from '../lib/api'
import { formatINR } from '../lib/format'
import { GroupedBarChart, SimpleLineChart } from '../components/Charts'

function KpiCard({ label, value, sub, accent = 'border-l-[#13A89E]' }) {
  return (
    <div className={`bg-white rounded-xl border border-slate-200 border-l-4 ${accent} p-4 shadow-sm`}>
      <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500">{label}</div>
      <div className="text-2xl font-bold text-[#0B2545] mt-1">{value}</div>
      {sub && <div className="text-xs text-slate-500 mt-1">{sub}</div>}
    </div>
  )
}

export default function CommandCenterView() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [processing, setProcessing] = useState(false)
  const [banner, setBanner] = useState('')
  const [err, setErr] = useState('')

  async function load() {
    setLoading(true)
    setErr('')
    try {
      const res = await apiFetch('/api/dashboard')
      setData(res)
    } catch (e) {
      setErr(e.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  async function handleProcessNov() {
    setProcessing(true)
    setBanner('')
    setErr('')
    try {
      const res = await apiFetch('/api/pipeline/process-november', { method: 'POST' })
      setBanner(
        `Processed November 2026: Bank (${res.bank.auto_posted} auto-posted, ${res.bank.queued} queued), ` +
          `Messages (${res.messages.auto_posted} auto-posted), Reconciled (${res.reconciled.matched} matched).`
      )
      await load()
    } catch (e) {
      setErr(e.message)
    } finally {
      setProcessing(false)
    }
  }

  if (loading) return <div className="py-16 text-center text-slate-500 text-sm">Loading workspace metrics...</div>
  if (err) return <div className="p-4 bg-red-50 border border-red-200 text-red-700 rounded-xl text-sm">{err}</div>

  const k = data.kpis
  const cashDates = data.cash_trend.map((c) => c.date)
  const cashVals = data.cash_trend.map((c) => c.balance_paise)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-600">
          Real-time ledger KPIs, cash trend, and automated month-end ingestion.
        </p>
        <div className="flex items-center gap-2.5">
          <button
            onClick={load}
            className="px-3.5 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 flex items-center gap-1.5 cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
          <button
            onClick={handleProcessNov}
            disabled={processing}
            className="px-4 py-2 rounded-xl bg-[#13A89E] hover:bg-[#0E8A82] disabled:opacity-60 text-white text-xs font-semibold shadow-sm flex items-center gap-1.5 cursor-pointer"
          >
            <Play className="w-3.5 h-3.5" />
            {processing ? 'Processing...' : 'Process Pending Month (Nov 2026) & Reconcile'}
          </button>
        </div>
      </div>

      {banner && (
        <div className="p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm">
          {banner}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <KpiCard label="Cash & Bank Balance" value={formatINR(k.cash_paise)} sub="Accounts 1000 + 1010" />
        <KpiCard label={`Revenue (${k.latest_month})`} value={formatINR(k.month_revenue_paise)} sub="Food, Beverage & Catering" />
        <KpiCard
          label={`Net Profit (${k.latest_month})`}
          value={formatINR(k.month_profit_paise)}
          accent={k.month_profit_paise >= 0 ? 'border-l-emerald-500' : 'border-l-red-500'}
        />
        <KpiCard
          label="Receivables / Payables"
          value={formatINR(k.ar_paise)}
          sub={`AP: ${formatINR(k.ap_paise)}`}
          accent="border-l-[#0B2545]"
        />
        <KpiCard
          label="Pending Approvals"
          value={k.pending_approvals}
          sub="Items awaiting human review"
          accent={k.pending_approvals > 0 ? 'border-l-amber-500' : 'border-l-emerald-500'}
        />
        <KpiCard label="Unreconciled Bank Lines" value={k.unreconciled_lines} sub="Awaiting match" />
        <KpiCard label="Flagged Anomalies" value={k.anomalies} sub="IsolationForest + IQR" accent="border-l-rose-500" />
        <KpiCard label="Posted Entries" value={k.posted_entries.toLocaleString()} sub={`${k.months_count} active months`} />
      </div>

      <div className="grid lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
          <h3 className="text-sm font-bold text-[#0B2545] mb-2">Monthly Revenue vs Expense</h3>
          <GroupedBarChart data={data.monthly_trend} />
        </div>
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
          <h3 className="text-sm font-bold text-[#0B2545] mb-3">Top Expense Categories</h3>
          <div className="space-y-2.5 max-h-[250px] overflow-y-auto pr-1">
            {data.expense_mix.map((e) => {
              const total = data.expense_mix.reduce((acc, x) => acc + x.amount_paise, 0) || 1
              const pct = Math.round((e.amount_paise / total) * 100)
              return (
                <div key={e.name}>
                  <div className="flex justify-between text-xs mb-1">
                    <span className="font-medium text-slate-700 truncate">{e.name}</span>
                    <span className="font-semibold text-[#0B2545]">{formatINR(e.amount_paise)} ({pct}%)</span>
                  </div>
                  <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                    <div className="h-full bg-[#13A89E] rounded-full" style={{ width: `${pct}%` }} />
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
        <h3 className="text-sm font-bold text-[#0B2545] mb-2">Cash & Bank Balance Trend (Last 90 Active Days)</h3>
        <SimpleLineChart
          labels={cashDates}
          seriesList={[{ name: 'Cash & Bank Balance', color: '#13A89E', values: cashVals }]}
        />
      </div>
    </div>
  )
}
