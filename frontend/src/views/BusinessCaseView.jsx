import React, { useEffect, useState } from 'react'
import { apiFetch } from '../lib/api'
import { SimpleLineChart } from '../components/Charts'

export default function BusinessCaseView() {
  const [inp, setInp] = useState({
    starter_price_inr: 299,
    pro_price_inr: 799,
    pro_mix_pct: 25,
    variable_cost_inr: 60,
    fixed_cost_monthly_inr: 20000,
    cac_inr: 600,
    monthly_churn_pct: 4,
    monthly_new_users_base: 18,
  })
  const [bc, setBc] = useState(null)

  async function compute(p = inp) {
    const res = await apiFetch('/api/business-case', { method: 'POST', body: JSON.stringify(p) })
    setBc(res)
  }

  useEffect(() => {
    compute(inp)
  }, [])

  if (!bc) return <div className="py-12 text-center text-sm text-slate-500">Computing unit economics...</div>

  const months = bc.scenarios.Base.map((r) => `M${r.month}`)

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-[#0B2545]">SaaS Unit Economics Inputs</h3>
          <button
            onClick={() => compute(inp)}
            className="px-4 py-1.5 rounded-xl bg-[#13A89E] text-white text-xs font-semibold cursor-pointer"
          >
            Recalculate
          </button>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          {[
            ['Starter Price (₹)', 'starter_price_inr'],
            ['Pro Price (₹)', 'pro_price_inr'],
            ['Pro Mix (%)', 'pro_mix_pct'],
            ['Variable Cost (₹)', 'variable_cost_inr'],
            ['Fixed Cost (₹/mo)', 'fixed_cost_monthly_inr'],
            ['CAC (₹)', 'cac_inr'],
            ['Monthly Churn (%)', 'monthly_churn_pct'],
            ['Base New Users/mo', 'monthly_new_users_base'],
          ].map(([lbl, key]) => (
            <div key={key}>
              <label className="block text-slate-500 mb-1">{lbl}</label>
              <input
                type="number"
                value={inp[key]}
                onChange={(e) => setInp({ ...inp, [key]: Number(e.target.value) })}
                className="w-full px-2.5 py-1.5 border border-slate-300 rounded-lg"
              />
            </div>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-bold text-slate-500 uppercase">Blended ARPU</div>
          <div className="text-xl font-bold text-[#0B2545] mt-1">₹{bc.blended_arpu_inr}</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-bold text-slate-500 uppercase">Contribution Margin</div>
          <div className="text-xl font-bold text-[#0B2545] mt-1">₹{bc.contribution_margin_inr}</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-bold text-slate-500 uppercase">Break-Even Users</div>
          <div className="text-xl font-bold text-[#13A89E] mt-1">
            {bc.breakeven_users_starter} Starter / {bc.breakeven_users_blended} Blended
          </div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-bold text-slate-500 uppercase">CAC Payback</div>
          <div className="text-xl font-bold text-[#0B2545] mt-1">{bc.payback_months} months</div>
        </div>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
        <h3 className="text-sm font-bold text-[#0B2545] mb-2">12-Month Net Profit Projection (3 Scenarios)</h3>
        <SimpleLineChart
          labels={months}
          seriesList={[
            { name: 'Conservative', color: '#EF4444', values: bc.scenarios.Conservative.map((r) => r.net_profit_inr * 100) },
            { name: 'Base', color: '#0B2545', values: bc.scenarios.Base.map((r) => r.net_profit_inr * 100) },
            { name: 'Optimistic', color: '#13A89E', values: bc.scenarios.Optimistic.map((r) => r.net_profit_inr * 100) },
          ]}
        />
      </div>

      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
        <h3 className="text-sm font-bold text-[#0B2545] mb-3">Break-Even Sensitivity (Users)</h3>
        <table className="w-full text-xs">
          <thead className="bg-slate-50 text-slate-500">
            <tr>
              {Object.keys(bc.sensitivity[0]).map((col) => (
                <th key={col} className="px-3 py-2 text-left">{col}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {bc.sensitivity.map((row, idx) => (
              <tr key={idx}>
                {Object.values(row).map((v, cIdx) => (
                  <td key={cIdx} className="px-3 py-2 font-mono">{v ?? '—'}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
