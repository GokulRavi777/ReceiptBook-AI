import React, { useEffect, useState } from 'react'
import { BookmarkPlus } from 'lucide-react'
import { apiFetch } from '../lib/api'
import { formatINR } from '../lib/format'
import { SimpleLineChart } from '../components/Charts'

export default function ForecastAndWhatIfView() {
  const [params, setParams] = useState({
    price_change_pct: 0,
    supplier_delay_days: 0,
    new_monthly_fixed_cost_inr: 0,
    rent_change_inr: 0,
    one_time_capex_inr: 0,
  })
  const [data, setData] = useState(null)
  const [saved, setSaved] = useState([])
  const [scenName, setScenName] = useState('Supplier Delay +15d')

  async function runSim(p = params) {
    const res = await apiFetch('/api/forecast', { method: 'POST', body: JSON.stringify(p) })
    setData(res)
  }

  useEffect(() => {
    runSim(params)
  }, [])

  if (!data) return <div className="py-12 text-center text-sm text-slate-500">Running 90-day SARIMAX forecast...</div>

  const { forecast: fc, what_if: wi } = data

  function saveScenario() {
    if (saved.length >= 5) return
    setSaved([
      ...saved,
      {
        name: scenName || `Scenario ${saved.length + 1}`,
        price: params.price_change_pct,
        delay: params.supplier_delay_days,
        day30: wi.scenario_metrics.day_30,
        day90: wi.scenario_metrics.day_90,
        minBal: wi.scenario_metrics.min_balance,
      },
    ])
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-bold text-slate-500 uppercase">Model</div>
          <div className="text-sm font-bold text-[#0B2545] mt-1">{fc.model_used}</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-bold text-slate-500 uppercase">Current Cash</div>
          <div className="text-lg font-bold text-[#0B2545] mt-1">{formatINR(fc.ending_cash_paise)}</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-bold text-slate-500 uppercase">30d Backtest sMAPE</div>
          <div className="text-lg font-bold text-[#0B2545] mt-1">
            {fc.backtest.model_smape}% <span className="text-xs text-slate-400">vs {fc.backtest.naive_smape}% naive</span>
          </div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-bold text-slate-500 uppercase">MIN_CASH Breach</div>
          <div className="text-lg font-bold text-emerald-700 mt-1">{fc.first_breach_date || 'No breach'}</div>
        </div>
      </div>

      {/* What-If Controls */}
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-[#0B2545]">What-If Scenario Simulator</h3>
          <button
            onClick={() => runSim(params)}
            className="px-4 py-1.5 rounded-xl bg-[#13A89E] hover:bg-[#0E8A82] text-white text-xs font-semibold cursor-pointer"
          >
            Simulate Scenario
          </button>
        </div>
        <div className="grid sm:grid-cols-5 gap-3 text-xs">
          <div>
            <label className="block text-slate-500 mb-1">Price Change ({params.price_change_pct}%)</label>
            <input
              type="range"
              min="-20"
              max="20"
              value={params.price_change_pct}
              onChange={(e) => setParams({ ...params, price_change_pct: Number(e.target.value) })}
              className="w-full accent-[#13A89E]"
            />
          </div>
          <div>
            <label className="block text-slate-500 mb-1">Supplier Delay ({params.supplier_delay_days}d)</label>
            <input
              type="range"
              min="0"
              max="30"
              value={params.supplier_delay_days}
              onChange={(e) => setParams({ ...params, supplier_delay_days: Number(e.target.value) })}
              className="w-full accent-[#13A89E]"
            />
          </div>
          <div>
            <label className="block text-slate-500 mb-1">New Fixed Cost (₹/mo)</label>
            <input
              type="number"
              value={params.new_monthly_fixed_cost_inr}
              onChange={(e) => setParams({ ...params, new_monthly_fixed_cost_inr: Number(e.target.value) })}
              className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg"
            />
          </div>
          <div>
            <label className="block text-slate-500 mb-1">Rent Change (₹/mo)</label>
            <input
              type="number"
              value={params.rent_change_inr}
              onChange={(e) => setParams({ ...params, rent_change_inr: Number(e.target.value) })}
              className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg"
            />
          </div>
          <div>
            <label className="block text-slate-500 mb-1">One-Time Capex (₹)</label>
            <input
              type="number"
              value={params.one_time_capex_inr}
              onChange={(e) => setParams({ ...params, one_time_capex_inr: Number(e.target.value) })}
              className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg"
            />
          </div>
        </div>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
        <h3 className="text-sm font-bold text-[#0B2545] mb-3">90-Day Projected Cash Balance: Base vs What-If</h3>
        <SimpleLineChart
          labels={fc.dates}
          threshold={fc.min_cash_paise}
          seriesList={[
            { name: 'Base Forecast', color: '#0B2545', values: wi.base_balance_paise },
            { name: 'What-If Scenario', color: '#13A89E', values: wi.scenario_balance_paise, dashed: true },
          ]}
        />
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-4">
        <table className="w-full text-xs">
          <thead className="bg-slate-50 text-slate-500 uppercase">
            <tr>
              <th className="px-3 py-2 text-left">Horizon Metric</th>
              <th className="px-3 py-2 text-right">Base</th>
              <th className="px-3 py-2 text-right">Scenario</th>
              <th className="px-3 py-2 text-right">Delta</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {[
              ['Day 30 Cash', wi.base_metrics.day_30, wi.scenario_metrics.day_30, wi.delta.day_30],
              ['Day 60 Cash', wi.base_metrics.day_60, wi.scenario_metrics.day_60, wi.delta.day_60],
              ['Day 90 Cash', wi.base_metrics.day_90, wi.scenario_metrics.day_90, wi.delta.day_90],
              ['Min Cash Balance', wi.base_metrics.min_balance, wi.scenario_metrics.min_balance, wi.delta.min_balance],
            ].map(([lbl, b, s, d]) => (
              <tr key={lbl}>
                <td className="px-3 py-2 font-medium">{lbl}</td>
                <td className="px-3 py-2 text-right font-mono">{formatINR(b)}</td>
                <td className="px-3 py-2 text-right font-mono">{formatINR(s)}</td>
                <td className="px-3 py-2 text-right font-mono font-bold text-[#13A89E]">{formatINR(d)}</td>
              </tr>
            ))}
          </tbody>
        </table>

        <div className="flex gap-2 pt-2">
          <input
            type="text"
            value={scenName}
            onChange={(e) => setScenName(e.target.value)}
            className="flex-1 px-3 py-1.5 text-xs border border-slate-300 rounded-xl"
          />
          <button
            onClick={saveScenario}
            disabled={saved.length >= 5}
            className="px-4 py-1.5 rounded-xl bg-[#0B2545] text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
          >
            <BookmarkPlus className="w-3.5 h-3.5" /> Save Scenario ({saved.length}/5)
          </button>
        </div>

        {saved.length > 0 && (
          <table className="w-full text-xs border border-slate-200 rounded-xl overflow-hidden">
            <thead className="bg-slate-50 text-slate-500">
              <tr>
                <th className="px-3 py-2 text-left">Name</th>
                <th className="px-3 py-2">Price %</th>
                <th className="px-3 py-2">Delay</th>
                <th className="px-3 py-2 text-right">Day 30</th>
                <th className="px-3 py-2 text-right">Day 90</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {saved.map((s, idx) => (
                <tr key={idx}>
                  <td className="px-3 py-2 font-semibold">{s.name}</td>
                  <td className="px-3 py-2 text-center">{s.price}%</td>
                  <td className="px-3 py-2 text-center">{s.delay}d</td>
                  <td className="px-3 py-2 text-right font-mono">{formatINR(s.day30)}</td>
                  <td className="px-3 py-2 text-right font-mono">{formatINR(s.day90)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
