import React, { useEffect, useState } from 'react'
import { apiFetch } from '../lib/api'
import { formatINR } from '../lib/format'

const MONTHS = ['2026-10', '2026-09', '2026-08', '2026-07', '2026-06', '2026-05', '2026-04', '2026-03', '2026-02', '2026-01', '2025-12', '2026-11']

export default function InsightsView() {
  const [month, setMonth] = useState('2026-10')
  const [data, setData] = useState(null)

  useEffect(() => {
    apiFetch(`/api/insights?month=${month}`).then(setData)
  }, [month])

  if (!data) return <div className="py-12 text-center text-sm text-slate-500">Analyzing anomalies & variances...</div>

  const { anomalies, variance } = data

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-bold text-[#0B2545]">CFO Commentary & Variance ({month})</h3>
        <select
          value={month}
          onChange={(e) => setMonth(e.target.value)}
          className="px-3 py-1.5 text-xs border border-slate-300 rounded-xl bg-white"
        >
          {MONTHS.map((m) => (
            <option key={m}>{m}</option>
          ))}
        </select>
      </div>

      <div className="bg-gradient-to-r from-[#0B2545] to-[#153E75] text-white rounded-2xl p-5 shadow-sm space-y-3">
        <div className="text-xs font-bold uppercase tracking-wider text-teal-300">
          CFO Summary ({variance.commentary_source})
        </div>
        <p className="text-sm leading-relaxed text-slate-100">{variance.commentary}</p>
        <div className="pt-2 border-t border-white/15 space-y-1">
          {variance.recommended_actions.map((a, i) => (
            <div key={i} className="text-xs text-teal-100">
              {i + 1}. {a}
            </div>
          ))}
        </div>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
        <h3 className="text-sm font-bold text-[#0B2545] mb-3">Budget vs Actual ({month})</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase">
              <tr>
                <th className="px-3 py-2 text-left">Category</th>
                <th className="px-3 py-2 text-right">Budget</th>
                <th className="px-3 py-2 text-right">Actual</th>
                <th className="px-3 py-2 text-right">Variance</th>
                <th className="px-3 py-2 text-right">%</th>
                <th className="px-3 py-2 text-center">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {variance.variances.map((v) => (
                <tr key={v.account_code}>
                  <td className="px-3 py-2 font-medium">{v.account_code} {v.account_name}</td>
                  <td className="px-3 py-2 text-right font-mono">{formatINR(v.budget_paise)}</td>
                  <td className="px-3 py-2 text-right font-mono">{formatINR(v.actual_paise)}</td>
                  <td className="px-3 py-2 text-right font-mono">{formatINR(v.variance_paise)}</td>
                  <td className="px-3 py-2 text-right font-mono">{v.variance_pct > 0 ? `+${v.variance_pct}%` : `${v.variance_pct}%`}</td>
                  <td className="px-3 py-2 text-center">
                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${v.flagged ? 'bg-amber-100 text-amber-800' : 'bg-emerald-100 text-emerald-800'}`}>
                      {v.flagged ? '>10% Flag' : 'OK'}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
        <h3 className="text-sm font-bold text-[#0B2545] mb-3">
          Flagged Expense Anomalies ({anomalies.summary.flagged_count} of {anomalies.summary.total_expenses})
        </h3>
        <div className="overflow-x-auto max-h-[340px]">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase">
              <tr>
                <th className="px-3 py-2 text-left">Date</th>
                <th className="px-3 py-2 text-left">Category</th>
                <th className="px-3 py-2 text-left">Narration</th>
                <th className="px-3 py-2 text-right">Amount</th>
                <th className="px-3 py-2 text-left">Reasons</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {anomalies.flagged.map((f) => (
                <tr key={f.entry_id}>
                  <td className="px-3 py-2 font-mono">{f.entry_date}</td>
                  <td className="px-3 py-2">{f.account_name}</td>
                  <td className="px-3 py-2 max-w-xs truncate">{f.narration}</td>
                  <td className="px-3 py-2 text-right font-mono font-bold">{formatINR(f.amount_paise)}</td>
                  <td className="px-3 py-2 text-rose-700">{f.reasons}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
