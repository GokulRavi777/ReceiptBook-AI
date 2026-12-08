import React, { useEffect, useState } from 'react'
import { Lock, ShieldAlert, ShieldCheck, Unlock } from 'lucide-react'
import { apiFetch } from '../lib/api'
import { formatINR } from '../lib/format'

const MONTHS = ['2026-11', '2026-10', '2026-09', '2026-08', '2026-07', '2026-06', '2026-05', '2026-04', '2026-03', '2026-02', '2026-01', '2025-12']

export default function PeriodCloseAndAuditView() {
  const [month, setMonth] = useState('2026-11')
  const [data, setData] = useState(null)
  const [reopenReason, setReopenReason] = useState('')
  const [auditRes, setAuditRes] = useState(null)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')

  async function load(m = month) {
    const res = await apiFetch(`/api/close/${m}`)
    setData(res)
  }

  useEffect(() => {
    load(month)
  }, [month])

  async function postAction(url, body = null, message = '') {
    setErr('')
    setMsg('')
    try {
      const res = await apiFetch(url, { method: 'POST', body: body ? JSON.stringify(body) : undefined })
      if (message) setMsg(message)
      await load(month)
      return res
    } catch (e) {
      setErr(e.message)
    }
  }

  if (!data) return <div className="py-12 text-center text-sm text-slate-500">Loading period close checklist...</div>

  const chk = data.checklist

  return (
    <div className="space-y-6">
      {msg && <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl text-sm">{msg}</div>}
      {err && <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-xl text-sm">{err}</div>}

      <div className="grid lg:grid-cols-2 gap-6">
        {/* Period Close Checklist */}
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-[#0B2545]">Period Close Checklist</h3>
            <div className="flex items-center gap-2">
              <select value={month} onChange={(e) => setMonth(e.target.value)} className="px-3 py-1.5 text-xs border border-slate-300 rounded-xl bg-white">
                {MONTHS.map((m) => (
                  <option key={m}>{m}</option>
                ))}
              </select>
              <span className={`px-2.5 py-1 rounded-full text-xs font-bold ${chk.status === 'CLOSED' ? 'bg-slate-800 text-white' : 'bg-teal-100 text-teal-800'}`}>
                {chk.status}
              </span>
            </div>
          </div>

          <div className="space-y-2 text-xs">
            {[
              ['All bank lines matched or ignored', chk.bank_lines_ok, `${chk.unmatched_bank_count} unmatched`],
              ['Approval queue empty for month', chk.approval_queue_ok, `${chk.pending_approvals_count} pending`],
              ['Monthly depreciation posted (₹3,333.33)', chk.depreciation_posted, chk.depreciation_posted ? 'Posted' : 'Missing'],
              ['Trial balance balanced', chk.trial_balance_ok, chk.trial_balance_ok ? 'Balanced' : 'Unbalanced'],
            ].map(([lbl, ok, det]) => (
              <div key={lbl} className="flex items-center justify-between p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                <span>{ok ? '✅' : '❌'} <b>{lbl}</b></span>
                <span className="text-slate-500">{det}</span>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-3 gap-2 text-xs">
            <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-slate-500">GST Output</div>
              <div className="font-bold text-[#0B2545]">{formatINR(chk.gst_output_paise)}</div>
            </div>
            <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-slate-500">GST Input</div>
              <div className="font-bold text-[#0B2545]">{formatINR(chk.gst_input_paise)}</div>
            </div>
            <div className="p-2.5 rounded-xl bg-teal-50 border border-teal-200">
              <div className="text-teal-700">Net GST Payable</div>
              <div className="font-bold text-teal-900">{formatINR(chk.gst_net_payable_paise)}</div>
            </div>
          </div>

          <div className="flex flex-wrap gap-2 pt-1">
            {!chk.depreciation_posted && (
              <button
                onClick={() => postAction(`/api/close/${month}/depreciation`, null, `Posted depreciation for ${month}.`)}
                className="px-4 py-2 rounded-xl bg-[#0B2545] text-white text-xs font-semibold cursor-pointer"
              >
                Post Monthly Depreciation
              </button>
            )}
            {chk.status === 'OPEN' ? (
              <button
                disabled={!chk.can_lock}
                onClick={() => postAction(`/api/close/${month}/lock`, null, `Period ${month} locked.`)}
                className="px-4 py-2 rounded-xl bg-[#13A89E] hover:bg-[#0E8A82] disabled:opacity-40 text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
              >
                <Lock className="w-3.5 h-3.5" /> Lock Period (CLOSED)
              </button>
            ) : (
              <div className="flex gap-2 w-full">
                <input
                  type="text"
                  value={reopenReason}
                  onChange={(e) => setReopenReason(e.target.value)}
                  placeholder="Reason to reopen closed period..."
                  className="flex-1 px-3 py-1.5 text-xs border border-slate-300 rounded-xl"
                />
                <button
                  onClick={() => postAction(`/api/close/${month}/reopen`, { reason: reopenReason }, `Period ${month} reopened.`)}
                  className="px-4 py-1.5 rounded-xl bg-amber-600 text-white text-xs font-semibold flex items-center gap-1 cursor-pointer"
                >
                  <Unlock className="w-3.5 h-3.5" /> Reopen
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Tamper-Evident Audit Chain */}
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-4">
          <h3 className="text-sm font-bold text-[#0B2545]">SHA-256 Tamper-Evident Audit Chain</h3>
          <div className="flex flex-wrap gap-2">
            <button
              onClick={async () => {
                const res = await postAction('/api/audit/verify')
                if (res) setAuditRes(res)
              }}
              className="px-3.5 py-2 rounded-xl bg-[#13A89E] text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
            >
              <ShieldCheck className="w-4 h-4" /> Verify Audit Chain
            </button>
            <button
              onClick={() => postAction('/api/audit/tamper', null, 'Modified one audit_log row (backup saved). Click Verify Audit Chain to detect it.')}
              className="px-3.5 py-2 rounded-xl bg-rose-600 text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
            >
              <ShieldAlert className="w-4 h-4" /> Run Tamper Test
            </button>
            <button
              onClick={() => postAction('/api/audit/restore', null, 'Restored tampered audit_log row from backup.')}
              className="px-3.5 py-2 rounded-xl border border-slate-300 text-xs font-semibold cursor-pointer"
            >
              Restore Row
            </button>
          </div>

          {auditRes && (
            <div className={`p-3 rounded-xl text-xs font-semibold ${auditRes.valid ? 'bg-emerald-50 border border-emerald-200 text-emerald-800' : 'bg-rose-50 border border-rose-200 text-rose-800'}`}>
              {auditRes.valid
                ? `✓ Audit chain VALID across all ${auditRes.total} records.`
                : `✗ TAMPER DETECTED at audit_log id=${auditRes.broken_id}: ${auditRes.reason}`}
            </div>
          )}

          <div className="overflow-x-auto max-h-[260px]">
            <table className="w-full text-left text-[11px]">
              <thead className="bg-slate-50 text-slate-500 uppercase">
                <tr>
                  <th className="px-2 py-1.5">ID</th>
                  <th className="px-2 py-1.5">Actor</th>
                  <th className="px-2 py-1.5">Action</th>
                  <th className="px-2 py-1.5">Hash</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.audit_rows.map((r) => (
                  <tr key={r.id}>
                    <td className="px-2 py-1.5 font-mono">{r.id}</td>
                    <td className="px-2 py-1.5">{r.actor}</td>
                    <td className="px-2 py-1.5 font-semibold">{r.action}</td>
                    <td className="px-2 py-1.5 font-mono text-slate-500">{r.hash_prefix}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  )
}
