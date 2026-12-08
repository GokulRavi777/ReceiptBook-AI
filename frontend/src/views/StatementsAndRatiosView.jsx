import React, { useEffect, useState } from 'react'
import { Download } from 'lucide-react'
import { apiFetch, getToken } from '../lib/api'
import { formatINR } from '../lib/format'

export default function StatementsAndRatiosView() {
  const [dateFrom, setDateFrom] = useState('2025-12-01')
  const [dateTo, setDateTo] = useState('2026-10-31')
  const [subtab, setSubtab] = useState('pnl')
  const [data, setData] = useState(null)

  async function load() {
    const res = await apiFetch(`/api/statements?date_from=${dateFrom}&date_to=${dateTo}`)
    setData(res)
  }

  useEffect(() => {
    load()
  }, [])

  async function handleExport() {
    const res = await fetch(`/api/statements/export?date_from=${dateFrom}&date_to=${dateTo}`, {
      headers: { Authorization: `Bearer ${getToken()}` },
    })
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `Financial_Statements_${dateFrom}_to_${dateTo}.xlsx`
    a.click()
    URL.revokeObjectURL(url)
  }

  if (!data) return <div className="py-12 text-center text-sm text-slate-500">Loading financial statements...</div>

  const pnl = data.income_statement
  const bs = data.balance_sheet
  const cf = data.cash_flow
  const rat = data.ratios

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3 bg-white rounded-2xl border border-slate-200 p-4">
        <div className="flex flex-wrap gap-3">
          <div>
            <label className="block text-[11px] font-semibold text-slate-500 uppercase mb-1">From</label>
            <input type="text" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} className="px-3 py-1.5 text-xs border border-slate-300 rounded-xl" />
          </div>
          <div>
            <label className="block text-[11px] font-semibold text-slate-500 uppercase mb-1">To / As Of</label>
            <input type="text" value={dateTo} onChange={(e) => setDateTo(e.target.value)} className="px-3 py-1.5 text-xs border border-slate-300 rounded-xl" />
          </div>
          <button onClick={load} className="self-end px-4 py-1.5 rounded-xl bg-[#0B2545] text-white text-xs font-semibold cursor-pointer">
            Update
          </button>
        </div>
        <button
          onClick={handleExport}
          className="px-4 py-2 rounded-xl bg-[#13A89E] hover:bg-[#0E8A82] text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
        >
          <Download className="w-4 h-4" /> Export Excel (.xlsx)
        </button>
      </div>

      <div className="flex gap-2">
        {[
          { id: 'pnl', label: 'Income Statement (P&L)' },
          { id: 'bs', label: 'Balance Sheet' },
          { id: 'cf', label: 'Cash Flow (Direct)' },
          { id: 'ratios', label: 'Ratios & Break-Even' },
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

      {subtab === 'pnl' && (
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-4">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-[11px] text-slate-500">Total Revenue</div>
              <div className="text-lg font-bold text-[#0B2545]">{formatINR(pnl.total_revenue_paise)}</div>
            </div>
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-[11px] text-slate-500">Gross Profit</div>
              <div className="text-lg font-bold text-[#0B2545]">{formatINR(pnl.gross_profit_paise)}</div>
            </div>
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-[11px] text-slate-500">Total Expenses</div>
              <div className="text-lg font-bold text-[#0B2545]">{formatINR(pnl.total_expenses_paise)}</div>
            </div>
            <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200">
              <div className="text-[11px] text-emerald-700">Net Profit</div>
              <div className="text-lg font-bold text-emerald-800">{formatINR(pnl.net_profit_paise)}</div>
            </div>
          </div>
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase">
              <tr>
                <th className="px-3 py-2 text-left">Code</th>
                <th className="px-3 py-2 text-left">Account</th>
                <th className="px-3 py-2 text-left">Type</th>
                <th className="px-3 py-2 text-right">Amount</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {[...pnl.revenues, ...pnl.expenses].map((r) => (
                <tr key={r.code}>
                  <td className="px-3 py-2 font-mono">{r.code}</td>
                  <td className="px-3 py-2 font-medium">{r.name}</td>
                  <td className="px-3 py-2 text-slate-500">{r.type}</td>
                  <td className="px-3 py-2 text-right font-mono font-semibold">{formatINR(r.net_paise)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {subtab === 'bs' && (
        <div className="space-y-4">
          <div className={`p-3.5 rounded-xl border text-sm font-semibold ${bs.balanced ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-rose-50 border-rose-200 text-rose-800'}`}>
            {bs.balanced
              ? `✓ Accounting Equation Balanced: Assets (${formatINR(bs.total_assets_paise)}) = Liabilities (${formatINR(bs.total_liabilities_paise)}) + Equity (${formatINR(bs.total_equity_paise)})`
              : `Imbalance detected: ${formatINR(bs.difference_paise)}`}
          </div>
          <div className="grid md:grid-cols-3 gap-4">
            {[
              { title: 'Assets', items: bs.assets, total: bs.total_assets_paise },
              { title: 'Liabilities', items: bs.liabilities, total: bs.total_liabilities_paise },
              { title: 'Equity', items: bs.equity, total: bs.total_equity_paise },
            ].map((sec) => (
              <div key={sec.title} className="bg-white rounded-2xl border border-slate-200 p-4 shadow-sm">
                <h4 className="font-bold text-sm text-[#0B2545] mb-3">{sec.title}</h4>
                <div className="space-y-1.5 text-xs">
                  {sec.items.map((i) => (
                    <div key={i.code + i.name} className="flex justify-between py-1 border-b border-slate-100">
                      <span className="text-slate-600">{i.name}</span>
                      <span className="font-mono font-semibold">{formatINR(i.balance_paise)}</span>
                    </div>
                  ))}
                  <div className="flex justify-between pt-2 font-bold text-[#0B2545]">
                    <span>Total {sec.title}</span>
                    <span className="font-mono">{formatINR(sec.total)}</span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {subtab === 'cf' && (
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm">
          <table className="w-full text-xs">
            <tbody className="divide-y divide-slate-100">
              {[
                ['Operating Cash Flow', cf.operating_paise],
                ['Investing Cash Flow', cf.investing_paise],
                ['Financing Cash Flow', cf.financing_paise],
                ['Net Change in Cash', cf.net_change_paise],
                ['Beginning Cash & Bank', cf.beginning_cash_paise],
                ['Ending Cash & Bank', cf.ending_cash_paise],
              ].map(([k, v], i) => (
                <tr key={k} className={i >= 3 ? 'font-bold bg-slate-50' : ''}>
                  <td className="px-3 py-2.5">{k}</td>
                  <td className="px-3 py-2.5 text-right font-mono">{formatINR(v)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {subtab === 'ratios' && (
        <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-4">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-[11px] text-slate-500">Gross Margin</div>
              <div className="text-lg font-bold text-[#0B2545]">{rat.gross_margin_pct}%</div>
            </div>
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-[11px] text-slate-500">Net Margin</div>
              <div className="text-lg font-bold text-[#0B2545]">{rat.net_margin_pct}%</div>
            </div>
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-[11px] text-slate-500">Break-Even Sales</div>
              <div className="text-lg font-bold text-[#0B2545]">{formatINR(rat.break_even_sales_paise)}</div>
            </div>
            <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
              <div className="text-[11px] text-slate-500">Receivables / Payables Days</div>
              <div className="text-lg font-bold text-[#0B2545]">{rat.receivables_days}d / {rat.payables_days}d</div>
            </div>
          </div>
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-slate-500 uppercase">
              <tr>
                <th className="px-3 py-2 text-left">Account</th>
                <th className="px-3 py-2 text-left">Type</th>
                <th className="px-3 py-2 text-right">Amount</th>
                <th className="px-3 py-2 text-right">% of Revenue</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rat.cost_classification_table.map((c) => (
                <tr key={c.code}>
                  <td className="px-3 py-2">{c.code} {c.name}</td>
                  <td className="px-3 py-2">
                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${c.classification === 'Fixed' ? 'bg-slate-200 text-slate-800' : 'bg-teal-100 text-teal-800'}`}>
                      {c.classification}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-right font-mono">{formatINR(c.amount_paise)}</td>
                  <td className="px-3 py-2 text-right font-mono">{c.pct_of_revenue}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
