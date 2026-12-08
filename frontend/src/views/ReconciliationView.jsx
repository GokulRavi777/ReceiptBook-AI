import React, { useEffect, useState } from 'react'
import { Check, GitCompare, X } from 'lucide-react'
import { apiFetch } from '../lib/api'
import { formatINR } from '../lib/format'

const MONTHS = ['ALL', '2026-11', '2026-10', '2026-09', '2026-08', '2026-07', '2026-06', '2026-05', '2026-04', '2026-03', '2026-02', '2026-01', '2025-12']

export default function ReconciliationView() {
  const [month, setMonth] = useState('ALL')
  const [data, setData] = useState(null)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')

  async function load(m = month) {
    setErr('')
    try {
      const q = m === 'ALL' ? '' : `?month=${m}`
      const res = await apiFetch(`/api/reconcile${q}`)
      setData(res)
    } catch (e) {
      setErr(e.message)
    }
  }

  useEffect(() => {
    load(month)
  }, [month])

  async function runMatch() {
    setMsg('')
    const q = month === 'ALL' ? '' : `?month=${month}`
    const res = await apiFetch(`/api/reconcile/run${q}`, { method: 'POST' })
    setData(res)
    setMsg(`Matched ${res.matched.length} line(s), ${res.suggested.length} suggested.`)
  }

  async function act(id, action) {
    await apiFetch(`/api/reconcile/${id}/${action}`, { method: 'POST' })
    await load(month)
  }

  if (!data) return <div className="py-12 text-center text-sm text-slate-500">Loading reconciliation...</div>

  const brs = data.brs || {}

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <select
          value={month}
          onChange={(e) => setMonth(e.target.value)}
          className="px-3 py-2 text-xs border border-slate-300 rounded-xl bg-white font-medium"
        >
          {MONTHS.map((m) => (
            <option key={m} value={m}>
              {m === 'ALL' ? 'All Months' : m}
            </option>
          ))}
        </select>
        <button
          onClick={runMatch}
          className="px-4 py-2 rounded-xl bg-[#13A89E] hover:bg-[#0E8A82] text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
        >
          <GitCompare className="w-4 h-4" /> Run Reconciliation Engine
        </button>
      </div>

      {msg && <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl text-sm">{msg}</div>}
      {err && <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-xl text-sm">{err}</div>}

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-bold text-slate-500 uppercase">Total Matched</div>
          <div className="text-2xl font-bold text-[#0B2545] mt-1">{data.all_matched_count}</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-bold text-slate-500 uppercase">Suggested</div>
          <div className="text-2xl font-bold text-amber-600 mt-1">{data.all_suggested.length}</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-bold text-slate-500 uppercase">Unmatched Bank</div>
          <div className="text-2xl font-bold text-[#0B2545] mt-1">{data.unmatched_bank_lines.length}</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-bold text-slate-500 uppercase">Suspected Duplicates</div>
          <div className="text-2xl font-bold text-rose-600 mt-1">{data.suspected_duplicates.length}</div>
        </div>
      </div>

      {data.all_suggested.length > 0 && (
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-3">
          <h3 className="text-sm font-bold text-[#0B2545]">Suggested Matches (Score 0.50–0.80)</h3>
          {data.all_suggested.slice(0, 15).map((s) => (
            <div key={s.id} className="flex flex-wrap items-center justify-between gap-2 py-2 border-b border-slate-100 last:border-0 text-xs">
              <div>
                <span className="font-mono font-bold">Bank #{s.id}</span> ({s.txn_date}) — {s.narration} ·{' '}
                <b>{formatINR(s.credit_paise || s.debit_paise)}</b> ↔ Ledger #{s.matched_entry_id} (score {s.match_score})
              </div>
              <div className="flex gap-1.5">
                <button
                  onClick={() => act(s.id, 'confirm')}
                  className="px-2.5 py-1 rounded-lg bg-emerald-600 text-white font-semibold flex items-center gap-1 cursor-pointer"
                >
                  <Check className="w-3 h-3" /> Confirm
                </button>
                <button
                  onClick={() => act(s.id, 'reject')}
                  className="px-2.5 py-1 rounded-lg bg-slate-200 text-slate-700 font-semibold flex items-center gap-1 cursor-pointer"
                >
                  <X className="w-3 h-3" /> Reject
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {data.suspected_duplicates.length > 0 && (
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-2.5">
          <h3 className="text-sm font-bold text-[#0B2545]">Suspected Duplicate Bank Lines</h3>
          {data.suspected_duplicates.slice(0, 12).map((d) => (
            <div key={d.bank_line_id} className="flex items-center justify-between gap-3 py-1.5 border-b border-slate-100 last:border-0 text-xs">
              <span>
                <b>Bank #{d.bank_line_id}</b> ({d.txn_date}): {d.narration} — <b>{formatINR(d.amount_paise)}</b> (similar to #{d.duplicate_of_id}, {Math.round(d.similarity)}%)
              </span>
              <button
                onClick={() => act(d.bank_line_id, 'ignore')}
                className="px-3 py-1 rounded-lg border border-slate-300 hover:bg-slate-50 font-semibold cursor-pointer"
              >
                Ignore
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Bank Reconciliation Statement */}
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
        <h3 className="text-sm font-bold text-[#0B2545] mb-3">Bank Reconciliation Statement (BRS)</h3>
        <table className="w-full text-xs">
          <tbody className="divide-y divide-slate-100">
            {[
              ['Balance per Bank Statement', brs.balance_per_bank_paise],
              ['(+) Deposits in Transit (books, not yet on bank)', brs.deposits_in_transit_paise],
              ['(-) Outstanding Payments (books, not yet on bank)', brs.outstanding_payments_paise],
              ['(-) Unrecorded Bank Credits (unmatched)', brs.unrecorded_bank_credits_paise],
              ['(+) Unrecorded Bank Debits (unmatched)', brs.unrecorded_bank_debits_paise],
              ['(+/-) Rounding Adjustment (<= ₹1 matches)', brs.rounding_adjustment_paise],
              ['Reconciled Bank Balance', brs.reconciled_bank_balance_paise],
              ['Balance per Books (Account 1010)', brs.balance_per_books_paise],
              ['Difference (Must be ₹0.00)', brs.difference_paise],
            ].map(([label, val], idx) => (
              <tr key={label} className={idx >= 6 ? 'font-bold bg-slate-50' : ''}>
                <td className="px-3 py-2.5 text-slate-700">{label}</td>
                <td className="px-3 py-2.5 text-right font-mono text-[#0B2545]">{formatINR(val)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
