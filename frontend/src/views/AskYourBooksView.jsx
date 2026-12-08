import React, { useEffect, useState } from 'react'
import { Send } from 'lucide-react'
import { apiFetch } from '../lib/api'

export default function AskYourBooksView() {
  const [suggestions, setSuggestions] = useState([])
  const [question, setQuestion] = useState('')
  const [showSql, setShowSql] = useState(true)
  const [history, setHistory] = useState([])
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    apiFetch('/api/ask/suggestions').then(setSuggestions).catch(() => {})
  }, [])

  async function ask(qText) {
    const q = (qText || question).trim()
    if (!q) return
    setLoading(true)
    try {
      const res = await apiFetch('/api/ask', { method: 'POST', body: JSON.stringify({ question: q }) })
      setHistory([res, ...history])
      if (!qText) setQuestion('')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-4">
        <div className="flex items-center justify-between">
          <span className="text-xs text-slate-500">
            Executes read-only <code className="bg-slate-100 px-1 rounded">SELECT</code> queries on allowlisted views with SQLite authorizer guardrails.
          </span>
          <label className="flex items-center gap-2 text-xs font-semibold text-slate-700 cursor-pointer">
            <input type="checkbox" checked={showSql} onChange={(e) => setShowSql(e.target.checked)} className="accent-[#13A89E]" />
            Show SQL
          </label>
        </div>

        <div className="flex flex-wrap gap-2">
          {suggestions.map((s) => (
            <button
              key={s}
              onClick={() => ask(s)}
              className="px-3 py-1.5 rounded-full bg-slate-100 hover:bg-teal-50 border border-slate-200 text-xs font-medium text-slate-700 cursor-pointer"
            >
              {s}
            </button>
          ))}
        </div>

        <div className="flex gap-2">
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && ask()}
            placeholder="Ask a question about your books (e.g. 'Why did profit change in 2026-10?')"
            className="flex-1 px-4 py-2.5 text-sm border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-[#13A89E]"
          />
          <button
            disabled={loading}
            onClick={() => ask()}
            className="px-5 py-2.5 rounded-xl bg-[#13A89E] hover:bg-[#0E8A82] text-white text-sm font-semibold flex items-center gap-1.5 cursor-pointer"
          >
            <Send className="w-4 h-4" /> Ask
          </button>
        </div>
      </div>

      <div className="space-y-4">
        {history.map((item, idx) => (
          <div key={idx} className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-3">
            <div className="text-xs font-bold text-slate-500">Q: {item.question}</div>
            <div className={`p-3 rounded-xl text-sm ${item.refused ? 'bg-amber-50 border border-amber-200 text-amber-800' : 'bg-teal-50/50 border border-teal-200/60 text-[#0B2545]'}`}>
              {item.answer}
            </div>
            {item.cited_entry_ids?.length > 0 && (
              <div className="text-xs text-slate-500">
                Cited Ledger Entry IDs: <span className="font-mono font-semibold text-[#0B2545]">{item.cited_entry_ids.map((i) => `#${i}`).join(', ')}</span>
              </div>
            )}
            {showSql && item.sql && (
              <pre className="bg-slate-900 text-teal-300 p-3 rounded-xl text-xs overflow-x-auto">{item.sql}</pre>
            )}
            {item.rows?.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead className="bg-slate-50 text-slate-500">
                    <tr>
                      {Object.keys(item.rows[0]).map((col) => (
                        <th key={col} className="px-3 py-2 text-left">{col}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {item.rows.map((r, rIdx) => (
                      <tr key={rIdx}>
                        {Object.values(r).map((val, vIdx) => (
                          <td key={vIdx} className="px-3 py-2 font-mono">{String(val ?? '')}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
