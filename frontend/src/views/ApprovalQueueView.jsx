import React, { useEffect, useState } from 'react'
import { Check, CheckCheck, Sparkles, X } from 'lucide-react'
import { apiFetch } from '../lib/api'
import { formatINR } from '../lib/format'

export default function ApprovalQueueView({ coa = [] }) {
  const [data, setData] = useState({ pending: [], corrections: [] })
  const [edits, setEdits] = useState({})
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')

  async function load() {
    setErr('')
    try {
      const res = await apiFetch('/api/approval')
      setData(res)
      const initEdits = {}
      res.pending.forEach((item) => {
        const dr = item.proposal.lines.find((l) => l.debit_paise > 0)?.account_code || '5900'
        const cr = item.proposal.lines.find((l) => l.credit_paise > 0)?.account_code || '1010'
        const amt = item.proposal.lines.reduce((s, l) => s + l.debit_paise, 0) / 100
        initEdits[item.id] = { dr, cr, amt, note: '' }
      })
      setEdits(initEdits)
    } catch (e) {
      setErr(e.message)
    }
  }

  useEffect(() => {
    load()
  }, [])

  async function handleApprove(id, edited) {
    setErr('')
    setMsg('')
    const ed = edits[id]
    try {
      const body = edited
        ? {
            edited_lines: [
              { account_code: ed.dr, debit_paise: Math.round(ed.amt * 100), credit_paise: 0 },
              { account_code: ed.cr, debit_paise: 0, credit_paise: Math.round(ed.amt * 100) },
            ],
            note: ed.note || 'Edited inline',
          }
        : { note: ed?.note || 'Approved as proposed' }
      const res = await apiFetch(`/api/approval/${id}/approve`, { method: 'POST', body: JSON.stringify(body) })
      setMsg(
        res.learned_pattern
          ? `Posted Entry #${res.entry_id} and learned rule: '${res.learned_pattern}' → ${res.learned_account}`
          : `Approved & posted Entry #${res.entry_id}`
      )
      await load()
    } catch (e) {
      setErr(e.message)
    }
  }

  async function handleReject(id) {
    setErr('')
    try {
      await apiFetch(`/api/approval/${id}/reject`, {
        method: 'POST',
        body: JSON.stringify({ note: edits[id]?.note || 'Rejected by reviewer' }),
      })
      setMsg(`Rejected Queue #${id}`)
      await load()
    } catch (e) {
      setErr(e.message)
    }
  }

  async function handleBulk() {
    setErr('')
    try {
      const res = await apiFetch('/api/approval/bulk-approve', { method: 'POST' })
      setMsg(`Bulk-approved ${res.approved_count} low-risk item(s); skipped ${res.skipped_count} high-risk item(s).`)
      await load()
    } catch (e) {
      setErr(e.message)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-sm text-slate-600">
          Pending items: <b className="text-[#0B2545]">{data.pending.length}</b> · Inline edits automatically train the corrections memory.
        </div>
        <button
          onClick={handleBulk}
          className="px-4 py-2 rounded-xl bg-[#0B2545] hover:bg-[#163B6B] text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
        >
          <CheckCheck className="w-4 h-4" /> Bulk-Approve Low-Risk
        </button>
      </div>

      {msg && <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl text-sm">{msg}</div>}
      {err && <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-xl text-sm">{err}</div>}

      {data.pending.length === 0 ? (
        <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-slate-500 text-sm">
          Approval queue is empty. All flagged items have been resolved.
        </div>
      ) : (
        <div className="space-y-4">
          {data.pending.slice(0, 25).map((item) => {
            const ed = edits[item.id] || { dr: '5900', cr: '1010', amt: 100, note: '' }
            const failed = item.validation.results.filter((r) => !r.passed)
            return (
              <div key={item.id} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                  <div>
                    <span className="text-xs font-bold text-[#13A89E]">QUEUE #{item.id}</span>
                    <span className="mx-2 text-slate-300">|</span>
                    <span className="text-xs font-mono text-slate-500">{item.proposal.date}</span>
                    <h4 className="font-bold text-[#0B2545] text-sm mt-0.5">{item.proposal.narration}</h4>
                  </div>
                  <span className="px-2.5 py-1 rounded-full bg-amber-100 text-amber-800 text-xs font-bold">
                    {item.validation.decision} · Conf {item.proposal.confidence}
                  </span>
                </div>

                <div className="grid md:grid-cols-2 gap-4 text-xs">
                  <div className="bg-slate-50 rounded-xl p-3.5 border border-slate-200">
                    <div className="font-bold text-slate-700 mb-2">Proposed Journal Lines</div>
                    {item.proposal.lines.map((l, idx) => (
                      <div key={idx} className="flex justify-between py-1 border-b border-slate-200/60 last:border-0">
                        <span>{l.account_code}</span>
                        <span className="font-mono">
                          {l.debit_paise > 0 ? `Dr ${formatINR(l.debit_paise)}` : `Cr ${formatINR(l.credit_paise)}`}
                        </span>
                      </div>
                    ))}
                  </div>
                  <div className="bg-rose-50/50 rounded-xl p-3.5 border border-rose-200/60">
                    <div className="font-bold text-rose-900 mb-2">Flagged Rules</div>
                    {failed.map((r) => (
                      <div key={r.rule} className="py-0.5 text-rose-800">
                        <b>{r.rule} ({r.severity}):</b> {r.message}
                      </div>
                    ))}
                  </div>
                </div>

                <div className="grid sm:grid-cols-4 gap-3 pt-1">
                  <select
                    value={ed.dr}
                    onChange={(e) => setEdits({ ...edits, [item.id]: { ...ed, dr: e.target.value } })}
                    className="px-3 py-2 text-xs border border-slate-300 rounded-xl bg-white"
                  >
                    {coa.map((a) => (
                      <option key={a.code} value={a.code}>
                        Dr: {a.code} — {a.name}
                      </option>
                    ))}
                  </select>
                  <select
                    value={ed.cr}
                    onChange={(e) => setEdits({ ...edits, [item.id]: { ...ed, cr: e.target.value } })}
                    className="px-3 py-2 text-xs border border-slate-300 rounded-xl bg-white"
                  >
                    {coa.map((a) => (
                      <option key={a.code} value={a.code}>
                        Cr: {a.code} — {a.name}
                      </option>
                    ))}
                  </select>
                  <input
                    type="number"
                    value={ed.amt}
                    onChange={(e) => setEdits({ ...edits, [item.id]: { ...ed, amt: Number(e.target.value) } })}
                    className="px-3 py-2 text-xs border border-slate-300 rounded-xl"
                  />
                  <input
                    type="text"
                    placeholder="Reviewer note"
                    value={ed.note}
                    onChange={(e) => setEdits({ ...edits, [item.id]: { ...ed, note: e.target.value } })}
                    className="px-3 py-2 text-xs border border-slate-300 rounded-xl"
                  />
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    onClick={() => handleApprove(item.id, false)}
                    className="px-3.5 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-semibold flex items-center gap-1 cursor-pointer"
                  >
                    <Check className="w-3.5 h-3.5" /> Approve As-Is
                  </button>
                  <button
                    onClick={() => handleApprove(item.id, true)}
                    className="px-3.5 py-1.5 rounded-lg bg-[#13A89E] hover:bg-[#0E8A82] text-white text-xs font-semibold flex items-center gap-1 cursor-pointer"
                  >
                    <Sparkles className="w-3.5 h-3.5" /> Save Edit & Learn
                  </button>
                  <button
                    onClick={() => handleReject(item.id)}
                    className="px-3.5 py-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 text-xs font-semibold flex items-center gap-1 cursor-pointer"
                  >
                    <X className="w-3.5 h-3.5" /> Reject
                  </button>
                </div>
              </div>
            )
          })}
        </div>
      )}

      {/* Learned Corrections Table */}
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
        <h3 className="text-sm font-bold text-[#0B2545] mb-3">Learned Corrections Memory</h3>
        {data.corrections.length === 0 ? (
          <p className="text-xs text-slate-500">No corrections recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 uppercase">
                <tr>
                  <th className="px-3 py-2">Pattern</th>
                  <th className="px-3 py-2">Target Account</th>
                  <th className="px-3 py-2">Learned At</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.corrections.map((c) => (
                  <tr key={c.id}>
                    <td className="px-3 py-2 font-mono font-semibold">{c.pattern}</td>
                    <td className="px-3 py-2">{c.account_code}</td>
                    <td className="px-3 py-2 text-slate-500">{c.created_at}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
