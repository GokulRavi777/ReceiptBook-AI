import React, { useEffect, useState } from 'react'
import { ChevronDown, ChevronRight, FileUp, MessageSquarePlus, Receipt, ShieldAlert } from 'lucide-react'
import { apiFetch } from '../lib/api'
import { formatINR } from '../lib/format'

const SAMPLE_MSGS = [
  'paid ramesh 500 cash for transport',
  'bought milk 340 cash',
  'received 12000 from zenith for invoice',
  'UPI/DR/661209331/GANESH TRADERS/PYTM 4800',
  'paal vangi 420 cash',
]

export default function CaptureAndPostView() {
  const [tab, setTab] = useState('bank')
  const [errorRate, setErrorRate] = useState(0)
  const [showStress, setShowStress] = useState(false)
  const [msgDate, setMsgDate] = useState('2026-11-15')
  const [msgText, setMsgText] = useState(SAMPLE_MSGS[0])
  const [receipts, setReceipts] = useState([])
  const [selReceipt, setSelReceipt] = useState('')
  const [result, setResult] = useState(null)
  const [expandedRow, setExpandedRow] = useState(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState('')

  useEffect(() => {
    apiFetch('/api/capture/receipts')
      .then((list) => {
        setReceipts(list)
        if (list.length > 0) setSelReceipt(list[0])
      })
      .catch(() => {})
  }, [])

  async function runAction(fn) {
    setLoading(true)
    setErr('')
    try {
      const res = await fn()
      setResult(res)
    } catch (e) {
      setErr(e.message)
    } finally {
      setLoading(false)
    }
  }

  async function handleCsvUpload(e) {
    const file = e.target.files?.[0]
    if (!file) return
    const fd = new FormData()
    fd.append('file', file)
    await runAction(() => apiFetch(`/api/capture/csv?error_rate=${errorRate / 100}`, { method: 'POST', body: fd }))
  }

  return (
    <div className="space-y-5">
      {/* Guardrail Stress Test */}
      <div className="bg-white rounded-xl border border-slate-200 p-4">
        <button
          onClick={() => setShowStress(!showStress)}
          className="flex items-center justify-between w-full text-sm font-semibold text-[#0B2545] cursor-pointer"
        >
          <span className="flex items-center gap-2">
            <ShieldAlert className="w-4 h-4 text-[#13A89E]" /> Guardrail Stress Test (Fault Injection: {errorRate}%)
          </span>
          {showStress ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
        </button>
        {showStress && (
          <div className="mt-3 pt-3 border-t border-slate-100">
            <label className="text-xs text-slate-600 block mb-1">
              Fault Injection Rate: <b>{errorRate}%</b> (tests V1–V5 blocking before ledger writes)
            </label>
            <input
              type="range"
              min="0"
              max="50"
              step="5"
              value={errorRate}
              onChange={(e) => setErrorRate(Number(e.target.value))}
              className="w-full accent-[#13A89E]"
            />
          </div>
        )}
      </div>

      {/* Tabs */}
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="flex border-b border-slate-200 bg-slate-50/60 px-4 pt-3 gap-2">
          {[
            { id: 'bank', label: 'Bank Statement CSV', icon: FileUp },
            { id: 'message', label: 'Message Box', icon: MessageSquarePlus },
            { id: 'receipt', label: 'Receipt Scanner', icon: Receipt },
          ].map((t) => {
            const Icon = t.icon
            const active = tab === t.id
            return (
              <button
                key={t.id}
                onClick={() => setTab(t.id)}
                className={`px-4 py-2.5 text-xs font-semibold rounded-t-xl flex items-center gap-1.5 border-b-2 transition cursor-pointer ${
                  active
                    ? 'border-[#13A89E] text-[#0B2545] bg-white'
                    : 'border-transparent text-slate-500 hover:text-slate-800'
                }`}
              >
                <Icon className="w-3.5 h-3.5" /> {t.label}
              </button>
            )
          })}
        </div>

        <div className="p-6">
          {tab === 'bank' && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-3">
                <label className="px-4 py-2 rounded-xl border border-slate-300 hover:bg-slate-50 text-xs font-semibold text-slate-700 cursor-pointer">
                  Upload Bank CSV
                  <input type="file" accept=".csv" className="hidden" onChange={handleCsvUpload} />
                </label>
                <button
                  disabled={loading}
                  onClick={() =>
                    runAction(() =>
                      apiFetch('/api/capture/november-bank', {
                        method: 'POST',
                        body: JSON.stringify({ error_rate: errorRate / 100 }),
                      })
                    )
                  }
                  className="px-4 py-2 rounded-xl bg-[#13A89E] hover:bg-[#0E8A82] text-white text-xs font-semibold cursor-pointer"
                >
                  Load & Process Raw November Bank Statement
                </button>
                <button
                  disabled={loading}
                  onClick={() =>
                    runAction(() =>
                      apiFetch('/api/capture/reprocess-sample', {
                        method: 'POST',
                        body: JSON.stringify({ error_rate: errorRate / 100 }),
                      })
                    )
                  }
                  className="px-4 py-2 rounded-xl bg-[#0B2545] hover:bg-[#163B6B] text-white text-xs font-semibold cursor-pointer"
                >
                  Reprocess 15-Item Sample ({errorRate}% Fault Rate)
                </button>
              </div>
              <p className="text-xs text-slate-500">Required CSV columns: date, narration, debit, credit, balance.</p>
            </div>
          )}

          {tab === 'message' && (
            <div className="space-y-4 max-w-2xl">
              <div className="flex flex-wrap gap-2">
                {SAMPLE_MSGS.map((m) => (
                  <button
                    key={m}
                    onClick={() => setMsgText(m)}
                    className="px-2.5 py-1 rounded-full bg-slate-100 hover:bg-teal-50 text-xs text-slate-700 border border-slate-200 cursor-pointer"
                  >
                    {m}
                  </button>
                ))}
              </div>
              <div className="grid sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-500 mb-1">Date</label>
                  <input
                    type="text"
                    value={msgDate}
                    onChange={(e) => setMsgDate(e.target.value)}
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold text-slate-500 mb-1">Natural Language Message</label>
                  <input
                    type="text"
                    value={msgText}
                    onChange={(e) => setMsgText(e.target.value)}
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
                  />
                </div>
              </div>
              <button
                disabled={loading}
                onClick={() =>
                  runAction(() =>
                    apiFetch('/api/capture/message', {
                      method: 'POST',
                      body: JSON.stringify({ date: msgDate, text: msgText, error_rate: errorRate / 100 }),
                    })
                  )
                }
                className="px-5 py-2 rounded-xl bg-[#13A89E] hover:bg-[#0E8A82] text-white text-xs font-semibold cursor-pointer"
              >
                {loading ? 'Processing...' : 'Process Message'}
              </button>
            </div>
          )}

          {tab === 'receipt' && (
            <div className="space-y-4 max-w-xl">
              <label className="block text-xs font-semibold text-slate-500">Select Sample Receipt</label>
              <div className="flex gap-3">
                <select
                  value={selReceipt}
                  onChange={(e) => setSelReceipt(e.target.value)}
                  className="flex-1 px-3 py-2 text-sm border border-slate-300 rounded-xl bg-white"
                >
                  {receipts.map((r) => (
                    <option key={r} value={r}>
                      {r}
                    </option>
                  ))}
                </select>
                <button
                  disabled={loading || !selReceipt}
                  onClick={() =>
                    runAction(() =>
                      apiFetch(`/api/capture/receipt/${selReceipt}?error_rate=${errorRate / 100}`, {
                        method: 'POST',
                      })
                    )
                  }
                  className="px-4 py-2 rounded-xl bg-[#13A89E] hover:bg-[#0E8A82] text-white text-xs font-semibold cursor-pointer"
                >
                  Extract & Post
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {err && <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-xl text-sm">{err}</div>}

      {result && (
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-4">
          {result.already_imported && (
            <div className="p-3 bg-amber-50 border border-amber-200 text-amber-800 rounded-xl text-xs">
              November bank statement was already imported. Use &ldquo;Reprocess 15-Item Sample&rdquo; or reset workspace in Settings.
            </div>
          )}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-[11px] font-semibold text-slate-500">TOTAL</div>
              <div className="text-xl font-bold text-[#0B2545]">{result.counts.total}</div>
            </div>
            <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200">
              <div className="text-[11px] font-semibold text-emerald-700">AUTO_POSTED</div>
              <div className="text-xl font-bold text-emerald-800">{result.counts.auto_posted}</div>
            </div>
            <div className="p-3 rounded-xl bg-amber-50 border border-amber-200">
              <div className="text-[11px] font-semibold text-amber-700">QUEUED</div>
              <div className="text-xl font-bold text-amber-800">{result.counts.queued}</div>
            </div>
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200">
              <div className="text-[11px] font-semibold text-rose-700">REJECTED (CAUGHT)</div>
              <div className="text-xl font-bold text-rose-800">{result.counts.rejected}</div>
            </div>
          </div>

          {result.decisions?.length > 0 && (
            <div className="overflow-x-auto border border-slate-200 rounded-xl">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-500 uppercase">
                  <tr>
                    <th className="px-4 py-2.5">Date</th>
                    <th className="px-4 py-2.5">Narration</th>
                    <th className="px-4 py-2.5">Amount</th>
                    <th className="px-4 py-2.5">Conf</th>
                    <th className="px-4 py-2.5">Decision</th>
                    <th className="px-4 py-2.5">Rules</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {result.decisions.slice(0, 40).map((d, i) => {
                    const amt = d.proposal.lines.reduce((s, l) => s + l.debit_paise, 0)
                    const badgeCls =
                      d.decision === 'AUTO_POST'
                        ? 'bg-emerald-100 text-emerald-800'
                        : d.decision === 'QUEUED'
                        ? 'bg-amber-100 text-amber-800'
                        : 'bg-rose-100 text-rose-800'
                    return (
                      <React.Fragment key={i}>
                        <tr className="hover:bg-slate-50">
                          <td className="px-4 py-2.5 font-mono">{d.date}</td>
                          <td className="px-4 py-2.5 max-w-xs truncate">{d.narration}</td>
                          <td className="px-4 py-2.5 font-semibold">{formatINR(amt)}</td>
                          <td className="px-4 py-2.5">{d.confidence}</td>
                          <td className="px-4 py-2.5">
                            <span className={`px-2 py-0.5 rounded-full text-[11px] font-bold ${badgeCls}`}>{d.decision}</span>
                          </td>
                          <td className="px-4 py-2.5">
                            <button
                              onClick={() => setExpandedRow(expandedRow === i ? null : i)}
                              className="text-[#13A89E] font-semibold hover:underline cursor-pointer"
                            >
                              {expandedRow === i ? 'Hide' : 'Inspect'}
                            </button>
                          </td>
                        </tr>
                        {expandedRow === i && (
                          <tr className="bg-slate-50">
                            <td colSpan={6} className="px-4 py-3 space-y-1">
                              {d.results.map((r) => (
                                <div key={r.rule} className="text-xs flex items-center gap-2">
                                  <span>{r.passed ? '✅' : r.severity === 'BLOCK' ? '🛑' : '⚠️'}</span>
                                  <span className="font-bold">{r.rule}</span>
                                  <span className="text-slate-500">({r.severity}):</span>
                                  <span>{r.message}</span>
                                </div>
                              ))}
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
