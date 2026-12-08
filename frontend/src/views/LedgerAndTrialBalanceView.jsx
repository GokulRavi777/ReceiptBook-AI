import React, { useEffect, useState } from 'react'
import { RotateCcw, Search } from 'lucide-react'
import { apiFetch } from '../lib/api'
import { formatINR } from '../lib/format'

export default function LedgerAndTrialBalanceView({ coa = [] }) {
  const [subtab, setSubtab] = useState('journal')
  const [search, setSearch] = useState('')
  const [source, setSource] = useState('ALL')
  const [entries, setEntries] = useState([])
  const [detail, setDetail] = useState(null)
  const [revReason, setRevReason] = useState('Correction / Duplicate')
  const [acctCode, setAcctCode] = useState('1010')
  const [acctRows, setAcctRows] = useState([])
  const [tb, setTb] = useState(null)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')

  async function loadEntries() {
    const res = await apiFetch(`/api/ledger/entries?search=${encodeURIComponent(search)}&source=${source}`)
    setEntries(res)
  }

  async function loadDetail(id) {
    const res = await apiFetch(`/api/ledger/entries/${id}`)
    setDetail(res)
  }

  async function loadAccount(code) {
    const res = await apiFetch(`/api/ledger/account/${code}`)
    setAcctRows(res)
  }

  async function loadTB() {
    const res = await apiFetch('/api/ledger/trial-balance')
    setTb(res)
  }

  useEffect(() => {
    loadEntries()
  }, [source])

  useEffect(() => {
    if (subtab === 'account') loadAccount(acctCode)
    if (subtab === 'tb') loadTB()
  }, [subtab, acctCode])

  async function handleReverse(id) {
    setErr('')
    setMsg('')
    try {
      const res = await apiFetch(`/api/ledger/entries/${id}/reverse`, {
        method: 'POST',
        body: JSON.stringify({ reason: revReason }),
      })
      setMsg(`Created reversal entry #${res.reversal_entry_id} linked to #${id}.`)
      await loadEntries()
      await loadDetail(id)
    } catch (e) {
      setErr(e.message)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex gap-2 border-b border-slate-200 pb-2">
        {[
          { id: 'journal', label: 'Journal Explorer' },
          { id: 'account', label: 'Account Ledger' },
          { id: 'tb', label: 'Trial Balance' },
        ].map((t) => (
          <button
            key={t.id}
            onClick={() => setSubtab(t.id)}
            className={`px-4 py-2 rounded-xl text-xs font-semibold cursor-pointer ${
              subtab === t.id ? 'bg-[#0B2545] text-white' : 'bg-white border border-slate-200 text-slate-600'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {msg && <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl text-sm">{msg}</div>}
      {err && <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-xl text-sm">{err}</div>}

      {subtab === 'journal' && (
        <div className="grid lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200 p-4 shadow-sm space-y-3">
            <div className="flex flex-wrap gap-2">
              <div className="relative flex-1 min-w-[180px]">
                <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="text"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && loadEntries()}
                  placeholder="Search narration..."
                  className="w-full pl-9 pr-3 py-2 text-xs border border-slate-300 rounded-xl"
                />
              </div>
              <select
                value={source}
                onChange={(e) => setSource(e.target.value)}
                className="px-3 py-2 text-xs border border-slate-300 rounded-xl bg-white"
              >
                {['ALL', 'BANK', 'MESSAGE', 'RECEIPT', 'MANUAL', 'ADJUSTMENT', 'REVERSAL'].map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
              <button
                onClick={loadEntries}
                className="px-3.5 py-2 rounded-xl bg-[#13A89E] text-white text-xs font-semibold cursor-pointer"
              >
                Filter
              </button>
            </div>

            <div className="overflow-x-auto max-h-[480px]">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-500 uppercase sticky top-0">
                  <tr>
                    <th className="px-3 py-2">ID</th>
                    <th className="px-3 py-2">Date</th>
                    <th className="px-3 py-2">Narration</th>
                    <th className="px-3 py-2">Source</th>
                    <th className="px-3 py-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {entries.map((e) => (
                    <tr
                      key={e.id}
                      onClick={() => loadDetail(e.id)}
                      className={`hover:bg-teal-50/40 cursor-pointer ${detail?.id === e.id ? 'bg-teal-50' : ''}`}
                    >
                      <td className="px-3 py-2 font-mono font-bold">#{e.id}</td>
                      <td className="px-3 py-2 font-mono">{e.entry_date}</td>
                      <td className="px-3 py-2 max-w-xs truncate">{e.narration}</td>
                      <td className="px-3 py-2">{e.source}</td>
                      <td className="px-3 py-2">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                            e.status === 'POSTED' ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-200 text-slate-700'
                          }`}
                        >
                          {e.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
            {!detail ? (
              <div className="text-xs text-slate-400 py-16 text-center">Click an entry row to inspect lines & AI reasoning.</div>
            ) : (
              <div className="space-y-3 text-xs">
                <div className="font-bold text-sm text-[#0B2545]">
                  Entry #{detail.id} ({detail.status})
                </div>
                <div className="text-slate-600">{detail.narration}</div>
                <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 text-slate-600">
                  <b>Reasoning:</b> {detail.ai_reasoning || 'N/A'}
                </div>
                <table className="w-full text-left text-xs border border-slate-200 rounded-lg overflow-hidden">
                  <thead className="bg-slate-50">
                    <tr>
                      <th className="px-2 py-1.5">Account</th>
                      <th className="px-2 py-1.5">Debit</th>
                      <th className="px-2 py-1.5">Credit</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {detail.lines.map((l, idx) => (
                      <tr key={idx}>
                        <td className="px-2 py-1.5">{l.account_code} {l.name}</td>
                        <td className="px-2 py-1.5 font-mono">{l.debit_paise ? formatINR(l.debit_paise) : '—'}</td>
                        <td className="px-2 py-1.5 font-mono">{l.credit_paise ? formatINR(l.credit_paise) : '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {detail.status === 'POSTED' && (
                  <div className="pt-2 space-y-2 border-t border-slate-100">
                    <input
                      type="text"
                      value={revReason}
                      onChange={(e) => setRevReason(e.target.value)}
                      className="w-full px-3 py-1.5 border border-slate-300 rounded-lg text-xs"
                    />
                    <button
                      onClick={() => handleReverse(detail.id)}
                      className="w-full py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white font-semibold flex items-center justify-center gap-1.5 cursor-pointer"
                    >
                      <RotateCcw className="w-3.5 h-3.5" /> Reverse Entry
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {subtab === 'account' && (
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-4">
          <select
            value={acctCode}
            onChange={(e) => setAcctCode(e.target.value)}
            className="px-3 py-2 text-xs border border-slate-300 rounded-xl bg-white"
          >
            {coa.map((a) => (
              <option key={a.code} value={a.code}>
                {a.code} — {a.name}
              </option>
            ))}
          </select>
          <div className="overflow-x-auto max-h-[460px]">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 uppercase">
                <tr>
                  <th className="px-3 py-2">Date</th>
                  <th className="px-3 py-2">Narration</th>
                  <th className="px-3 py-2">Debit</th>
                  <th className="px-3 py-2">Credit</th>
                  <th className="px-3 py-2">Running Balance</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {acctRows.map((r, i) => (
                  <tr key={i}>
                    <td className="px-3 py-2 font-mono">{r.entry_date}</td>
                    <td className="px-3 py-2">{r.narration}</td>
                    <td className="px-3 py-2 font-mono">{r.debit_paise ? formatINR(r.debit_paise) : '—'}</td>
                    <td className="px-3 py-2 font-mono">{r.credit_paise ? formatINR(r.credit_paise) : '—'}</td>
                    <td className="px-3 py-2 font-mono font-bold">{formatINR(r.running_balance_paise)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {subtab === 'tb' && tb && (
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-4">
          <div className="grid sm:grid-cols-3 gap-4">
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-xs text-slate-500">Total Debits</div>
              <div className="text-lg font-bold text-[#0B2545]">{formatINR(tb.total_debit_paise)}</div>
            </div>
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-xs text-slate-500">Total Credits</div>
              <div className="text-lg font-bold text-[#0B2545]">{formatINR(tb.total_credit_paise)}</div>
            </div>
            <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200">
              <div className="text-xs text-emerald-700">Difference (Must be ₹0.00)</div>
              <div className="text-lg font-bold text-emerald-800">{formatINR(tb.difference_paise)}</div>
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 uppercase">
                <tr>
                  <th className="px-3 py-2">Code</th>
                  <th className="px-3 py-2">Account</th>
                  <th className="px-3 py-2">Type</th>
                  <th className="px-3 py-2">Debit</th>
                  <th className="px-3 py-2">Credit</th>
                  <th className="px-3 py-2">Net Balance</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {tb.rows.map((r) => (
                  <tr key={r.code}>
                    <td className="px-3 py-2 font-mono">{r.code}</td>
                    <td className="px-3 py-2 font-medium">{r.name}</td>
                    <td className="px-3 py-2 text-slate-500">{r.type}</td>
                    <td className="px-3 py-2 font-mono">{formatINR(r.total_debit_paise)}</td>
                    <td className="px-3 py-2 font-mono">{formatINR(r.total_credit_paise)}</td>
                    <td className="px-3 py-2 font-mono font-bold">{formatINR(r.net_balance_paise)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
