import React, { useEffect, useState } from 'react'
import { Play } from 'lucide-react'
import { apiFetch } from '../lib/api'
import { SimpleLineChart } from '../components/Charts'

export default function EvaluationView() {
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    apiFetch('/api/evaluation').then(setReport)
  }, [])

  async function runBench() {
    setLoading(true)
    try {
      const res = await apiFetch('/api/evaluation/run', { method: 'POST' })
      setReport(res)
    } finally {
      setLoading(false)
    }
  }

  if (!report) return <div className="py-12 text-center text-sm text-slate-500">Loading benchmarks...</div>

  const sweepRates = ['0%', '5%', '10%', '20%']
  const llmOnlyVals = report.error_rate_sweep.filter((r) => r.mode === 'LLM_ONLY').map((r) => r.ledger_error_rate_pct)
  const hybridVals = report.error_rate_sweep.filter((r) => r.mode === 'HYBRID').map((r) => r.ledger_error_rate_pct)

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <p className="text-sm text-slate-600">Architecture ablation, guardrail stress sweep, and 30-question accuracy.</p>
        <button
          disabled={loading}
          onClick={runBench}
          className="px-4 py-2 rounded-xl bg-[#13A89E] hover:bg-[#0E8A82] text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
        >
          <Play className="w-3.5 h-3.5" /> {loading ? 'Running...' : 'Run Benchmark Suite'}
        </button>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-bold text-slate-500 uppercase">Ask Your Books (30-Q)</div>
          <div className="text-xl font-bold text-[#0B2545] mt-1">
            {report.ask_books_qa.correct}/{report.ask_books_qa.total_questions} ({report.ask_books_qa.accuracy_pct}%)
          </div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-bold text-slate-500 uppercase">Citation Traceability</div>
          <div className="text-xl font-bold text-[#0B2545] mt-1">{report.ask_books_qa.traceability_pct}%</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-bold text-slate-500 uppercase">Forecast 30d sMAPE</div>
          <div className="text-xl font-bold text-[#0B2545] mt-1">{report.forecast_backtest.model_smape}%</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-bold text-slate-500 uppercase">Month-Close Speedup</div>
          <div className="text-xl font-bold text-[#13A89E] mt-1">{report.month_close_time.speedup_factor}x faster</div>
        </div>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
        <h3 className="text-sm font-bold text-[#0B2545] mb-3">1. Architecture Ablation (10% Fault Rate)</h3>
        <table className="w-full text-xs">
          <thead className="bg-slate-50 text-slate-500 uppercase">
            <tr>
              <th className="px-3 py-2 text-left">Mode</th>
              <th className="px-3 py-2 text-right">Correctness</th>
              <th className="px-3 py-2 text-right">Ledger Error Rate</th>
              <th className="px-3 py-2 text-right">Auto-Post</th>
              <th className="px-3 py-2 text-right">Review Rate</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {report.ablation.map((a) => (
              <tr key={a.mode}>
                <td className="px-3 py-2 font-bold text-[#0B2545]">{a.mode}</td>
                <td className="px-3 py-2 text-right font-mono">{a.posting_correctness_pct}%</td>
                <td className="px-3 py-2 text-right font-mono font-bold text-rose-600">{a.ledger_error_rate_pct}%</td>
                <td className="px-3 py-2 text-right font-mono">{a.auto_post_rate_pct}%</td>
                <td className="px-3 py-2 text-right font-mono">{a.review_rate_pct}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
        <h3 className="text-sm font-bold text-[#0B2545] mb-2">2. Guardrail Stress Sweep: Ledger Error Rate (%)</h3>
        <SimpleLineChart
          labels={sweepRates}
          seriesList={[
            { name: 'LLM_ONLY (Unvalidated)', color: '#EF4444', values: llmOnlyVals },
            { name: 'HYBRID (With Guardrails)', color: '#13A89E', values: hybridVals },
          ]}
        />
      </div>
    </div>
  )
}
