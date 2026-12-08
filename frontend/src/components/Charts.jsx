import React from 'react'
import { formatRupeesCompact } from '../lib/format'

export function GroupedBarChart({ data, height = 230 }) {
  if (!data || data.length === 0) return <div className="text-sm text-slate-400 py-8 text-center">No data</div>
  const maxVal = Math.max(...data.flatMap((d) => [d.revenue_paise, d.expense_paise]), 1)

  return (
    <div className="w-full overflow-x-auto">
      <div className="flex items-end gap-3 min-w-[540px] pt-4 pb-2 px-2" style={{ height }}>
        {data.map((d) => {
          const revH = Math.max(4, Math.round((d.revenue_paise / maxVal) * (height - 55)))
          const expH = Math.max(4, Math.round((d.expense_paise / maxVal) * (height - 55)))
          return (
            <div key={d.month} className="flex-1 flex flex-col items-center gap-1 group">
              <div className="flex items-end gap-1 h-full">
                <div
                  title={`Revenue: ${formatRupeesCompact(d.revenue_paise)}`}
                  className="w-3.5 rounded-t bg-[#13A89E] hover:bg-[#0E8A82] transition-all"
                  style={{ height: revH }}
                />
                <div
                  title={`Expense: ${formatRupeesCompact(d.expense_paise)}`}
                  className="w-3.5 rounded-t bg-[#0B2545] hover:bg-[#173E6E] transition-all"
                  style={{ height: expH }}
                />
              </div>
              <span className="text-[11px] font-medium text-slate-500 mt-1">{d.month.slice(2)}</span>
            </div>
          )
        })}
      </div>
      <div className="flex items-center justify-center gap-6 text-xs text-slate-600 mt-1">
        <span className="flex items-center gap-1.5">
          <span className="w-3 h-3 rounded-sm bg-[#13A89E] inline-block" /> Revenue
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-3 h-3 rounded-sm bg-[#0B2545] inline-block" /> Expense
        </span>
      </div>
    </div>
  )
}

export function SimpleLineChart({ seriesList, labels, height = 220, threshold = null }) {
  if (!seriesList || seriesList.length === 0 || !labels || labels.length === 0) {
    return <div className="text-sm text-slate-400 py-8 text-center">No chart data</div>
  }
  const allVals = seriesList.flatMap((s) => s.values)
  if (threshold !== null) allVals.push(threshold)
  const minV = Math.min(...allVals)
  const maxV = Math.max(...allVals)
  const span = Math.max(maxV - minV, 1)

  const w = 680
  const h = height
  const padX = 48
  const padY = 20

  const toX = (i) => padX + (i / Math.max(labels.length - 1, 1)) * (w - padX * 2)
  const toY = (v) => h - padY - ((v - minV) / span) * (h - padY * 2)

  return (
    <div className="w-full">
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-auto overflow-visible">
        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const val = minV + t * span
          const y = toY(val)
          return (
            <g key={t}>
              <line x1={padX} y1={y} x2={w - padX} y2={y} stroke="#E2E8F0" strokeDasharray="3 3" />
              <text x={padX - 6} y={y + 4} textAnchor="end" className="fill-slate-400 text-[10px]">
                {formatRupeesCompact(val)}
              </text>
            </g>
          )
        })}

        {threshold !== null && (
          <g>
            <line
              x1={padX}
              y1={toY(threshold)}
              x2={w - padX}
              y2={toY(threshold)}
              stroke="#EF4444"
              strokeDasharray="5 4"
              strokeWidth="1.5"
            />
            <text x={w - padX} y={toY(threshold) - 5} textAnchor="end" className="fill-red-500 text-[10px] font-semibold">
              MIN_CASH
            </text>
          </g>
        )}

        {seriesList.map((s) => {
          const pts = s.values.map((v, i) => `${toX(i).toFixed(1)},${toY(v).toFixed(1)}`).join(' ')
          return (
            <polyline
              key={s.name}
              fill="none"
              stroke={s.color}
              strokeWidth={s.width || 2.5}
              strokeDasharray={s.dashed ? '6 4' : undefined}
              points={pts}
            />
          )
        })}

        <text x={padX} y={h - 2} className="fill-slate-400 text-[10px]">
          {labels[0]}
        </text>
        <text x={w - padX} y={h - 2} textAnchor="end" className="fill-slate-400 text-[10px]">
          {labels[labels.length - 1]}
        </text>
      </svg>
      <div className="flex flex-wrap items-center justify-center gap-5 text-xs text-slate-600 mt-1">
        {seriesList.map((s) => (
          <span key={s.name} className="flex items-center gap-1.5">
            <span className="w-3.5 h-0.5 inline-block" style={{ backgroundColor: s.color }} /> {s.name}
          </span>
        ))}
      </div>
    </div>
  )
}
