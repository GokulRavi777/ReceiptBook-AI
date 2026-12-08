import React, { useEffect, useState } from 'react'
import { RotateCcw, Save } from 'lucide-react'
import { apiFetch } from '../lib/api'

export default function SettingsView({ onMetaUpdated }) {
  const [form, setForm] = useState(null)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')

  useEffect(() => {
    apiFetch('/api/settings').then((s) =>
      setForm({
        ...s,
        min_cash_inr: Math.round(s.min_cash_paise / 100),
      })
    )
  }, [])

  async function save(e) {
    e.preventDefault()
    setErr('')
    setMsg('')
    try {
      await apiFetch('/api/settings', {
        method: 'POST',
        body: JSON.stringify({
          business_name: form.business_name,
          llm_provider: form.llm_provider,
          confidence_threshold: Number(form.confidence_threshold),
          min_cash_paise: Math.round(Number(form.min_cash_inr) * 100),
          gst_sales_rate: Number(form.gst_sales_rate),
          gst_raw_rate: Number(form.gst_raw_rate),
          gst_std_rate: Number(form.gst_std_rate),
        }),
      })
      setMsg('Workspace settings saved!')
      if (onMetaUpdated) onMetaUpdated()
    } catch (ex) {
      setErr(ex.message)
    }
  }

  async function resetWorkspace() {
    setErr('')
    setMsg('')
    try {
      await apiFetch('/api/workspace/reset', { method: 'POST' })
      setMsg('Workspace reset to clean baseline (Dec 2025 – Oct 2026 processed, November 2026 pending).')
      if (onMetaUpdated) onMetaUpdated()
    } catch (ex) {
      setErr(ex.message)
    }
  }

  if (!form) return <div className="py-12 text-center text-sm text-slate-500">Loading settings...</div>

  return (
    <div className="space-y-6 max-w-3xl">
      {msg && <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl text-sm">{msg}</div>}
      {err && <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-xl text-sm">{err}</div>}

      <form onSubmit={save} className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4">
        <h3 className="text-sm font-bold text-[#0B2545]">Workspace & Guardrail Configuration</h3>
        <div>
          <label className="block text-xs font-semibold text-slate-500 mb-1">Workspace / Business Name</label>
          <input
            type="text"
            value={form.business_name}
            onChange={(e) => setForm({ ...form, business_name: e.target.value })}
            className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
          />
        </div>

        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-500 mb-1">AI Provider</label>
            <select
              value={form.llm_provider}
              onChange={(e) => setForm({ ...form, llm_provider: e.target.value })}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl bg-white"
            >
              <option value="mock">mock (Local Rules + AI Engine)</option>
              <option value="gemini">gemini (Live Gemini API)</option>
              <option value="anthropic">anthropic (Live Claude API)</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-500 mb-1">
              Confidence Threshold V8 ({form.confidence_threshold})
            </label>
            <input
              type="range"
              min="0.50"
              max="0.99"
              step="0.05"
              value={form.confidence_threshold}
              onChange={(e) => setForm({ ...form, confidence_threshold: Number(e.target.value) })}
              className="w-full accent-[#13A89E] mt-2"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-500 mb-1">MIN_CASH Alert Buffer (₹)</label>
            <input
              type="number"
              value={form.min_cash_inr}
              onChange={(e) => setForm({ ...form, min_cash_inr: Number(e.target.value) })}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-500 mb-1">GST Sales Rate</label>
            <input
              type="number"
              step="0.01"
              value={form.gst_sales_rate}
              onChange={(e) => setForm({ ...form, gst_sales_rate: Number(e.target.value) })}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-500 mb-1">GST Raw Materials Rate</label>
            <input
              type="number"
              step="0.01"
              value={form.gst_raw_rate}
              onChange={(e) => setForm({ ...form, gst_raw_rate: Number(e.target.value) })}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-500 mb-1">GST Standard Services Rate</label>
            <input
              type="number"
              step="0.01"
              value={form.gst_std_rate}
              onChange={(e) => setForm({ ...form, gst_std_rate: Number(e.target.value) })}
              className="w-full px-3 py-2 text-sm border border-slate-300 rounded-xl"
            />
          </div>
        </div>

        <button
          type="submit"
          className="px-5 py-2 rounded-xl bg-[#13A89E] hover:bg-[#0E8A82] text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
        >
          <Save className="w-4 h-4" /> Save Settings
        </button>
      </form>

      <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-3">
        <h3 className="text-sm font-bold text-[#0B2545]">Workspace Reset</h3>
        <p className="text-xs text-slate-500">
          Restores the workspace database to the initial baseline (Dec 2025 – Oct 2026 processed, November 2026 pending).
        </p>
        <button
          onClick={resetWorkspace}
          className="px-4 py-2 rounded-xl border border-rose-300 text-rose-700 hover:bg-rose-50 text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
        >
          <RotateCcw className="w-4 h-4" /> Reset & Re-initialize Workspace
        </button>
      </div>
    </div>
  )
}
