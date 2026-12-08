import React from 'react'
import {
  ArrowRight,
  BarChart3,
  BookOpen,
  CheckCircle2,
  FileSpreadsheet,
  Lock,
  MessageSquareText,
  ShieldCheck,
  Sparkles,
  TrendingUp,
} from 'lucide-react'

const FEATURES = [
  {
    icon: Sparkles,
    title: 'AI Ingestion + 9-Rule Guardrails',
    desc: 'Parse bank feeds, UPI narrations, messages, and receipts. Deterministic rules (V1–V9) block unbalanced or invalid entries before they touch the ledger.',
  },
  {
    icon: CheckCircle2,
    title: 'Human-in-the-Loop Learning',
    desc: 'Low-confidence or anomalous transactions route to an approval queue. Inline edits automatically train future classifications.',
  },
  {
    icon: FileSpreadsheet,
    title: 'Reconciliation & Statements',
    desc: 'Optimal 1-to-1 bank matching, live P&L, Balance Sheet with equation verification, Direct Cash Flow, and one-click Excel export.',
  },
  {
    icon: TrendingUp,
    title: '90-Day Forecast & What-If',
    desc: 'SARIMAX & Exponential Smoothing cash balance projections with 80%/95% confidence bands and interactive scenario modeling.',
  },
  {
    icon: MessageSquareText,
    title: 'Ask Your Books (Read-Only SQL)',
    desc: 'Query your ledger in plain English with cited entry IDs, enforced by SQLite read-only views and strict authorizer guardrails.',
  },
  {
    icon: Lock,
    title: 'Period Close & SHA-256 Audit Chain',
    desc: 'Automated close checklists, monthly depreciation, period locking, and a tamper-evident SHA-256 hash chain over every state change.',
  },
]

export default function HomePage({ onGoLogin }) {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 bg-white/90 backdrop-blur border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-lg bg-[#0B2545] text-[#5EEAD4] flex items-center justify-center font-bold text-lg shadow-sm">
              <BookOpen className="w-5 h-5" />
            </div>
            <span className="font-bold text-lg tracking-tight text-[#0B2545]">ReceiptBooks AI</span>
          </div>
          <nav className="hidden md:flex items-center gap-7 text-sm font-medium text-slate-600">
            <a href="#features" className="hover:text-[#0B2545]">Platform</a>
            <a href="#guardrails" className="hover:text-[#0B2545]">Guardrails</a>
            <a href="#architecture" className="hover:text-[#0B2545]">Architecture</a>
          </nav>
          <div className="flex items-center gap-3">
            <button
              onClick={onGoLogin}
              className="px-4 py-2 text-sm font-semibold text-[#0B2545] hover:bg-slate-100 rounded-lg transition cursor-pointer"
            >
              Sign In
            </button>
            <button
              onClick={onGoLogin}
              className="px-4 py-2 text-sm font-semibold text-white bg-[#13A89E] hover:bg-[#0E8A82] rounded-lg shadow-sm transition flex items-center gap-1.5 cursor-pointer"
            >
              Launch Workspace <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="relative overflow-hidden bg-gradient-to-br from-[#0B2545] via-[#10325E] to-[#0E4D64] text-white">
        <div className="max-w-7xl mx-auto px-6 py-20 lg:py-24 grid lg:grid-cols-2 gap-12 items-center">
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-teal-500/20 border border-teal-400/40 text-teal-200 text-xs font-semibold mb-6">
              <ShieldCheck className="w-4 h-4" /> AI Proposes · Accounting Rules Dispose
            </div>
            <h1 className="text-4xl lg:text-5xl font-extrabold tracking-tight leading-tight">
              Autonomous Double-Entry Bookkeeping You Can Audit.
            </h1>
            <p className="mt-5 text-lg text-slate-200 leading-relaxed max-w-xl">
              Convert messy bank statements, payment messages, and receipts into verified double-entry books,
              reconcile in seconds, forecast cash 90 days out, and query your ledger in plain English.
            </p>
            <div className="mt-8 flex flex-wrap gap-4">
              <button
                onClick={onGoLogin}
                className="px-6 py-3 rounded-xl bg-[#13A89E] hover:bg-[#0E8A82] text-white font-semibold shadow-lg shadow-teal-950/30 transition flex items-center gap-2 cursor-pointer"
              >
                Sign In with Demo Credentials <ArrowRight className="w-4 h-4" />
              </button>
              <a
                href="#features"
                className="px-6 py-3 rounded-xl bg-white/10 hover:bg-white/20 text-white font-semibold border border-white/20 transition"
              >
                Explore Capabilities
              </a>
            </div>
            <div className="mt-8 flex items-center gap-6 text-xs text-slate-300">
              <span>✓ Integer-Paise Precision</span>
              <span>✓ Append-Only Ledger</span>
              <span>✓ SHA-256 Audit Chain</span>
            </div>
          </div>

          {/* Interactive-looking Architecture Preview Card */}
          <div className="bg-white/10 backdrop-blur-md border border-white/20 rounded-2xl p-6 shadow-2xl">
            <div className="flex items-center justify-between border-b border-white/15 pb-3 mb-4">
              <span className="text-xs font-semibold uppercase tracking-wider text-teal-300">
                Verification Pipeline
              </span>
              <span className="text-xs bg-emerald-500/20 text-emerald-300 px-2.5 py-0.5 rounded-full border border-emerald-400/30">
                0% Ledger Error Rate
              </span>
            </div>
            <div className="space-y-3 text-sm">
              <div className="bg-slate-900/50 rounded-xl p-3.5 border border-white/10">
                <div className="text-xs text-slate-400">1. Raw Input</div>
                <div className="font-mono text-xs text-slate-100 mt-1">
                  UPI/DR/481920112948/AAVIN DAIRY/ICICI/MILK · ₹6,300.00
                </div>
              </div>
              <div className="bg-slate-900/50 rounded-xl p-3.5 border border-white/10">
                <div className="text-xs text-slate-400">2. AI Proposal (Confidence 0.95)</div>
                <div className="mt-1 text-xs text-teal-200 font-medium">
                  Dr 5000 Raw Materials ₹6,000.00 · Dr 1100 GST Input ₹300.00 · Cr 1010 Bank ₹6,300.00
                </div>
              </div>
              <div className="bg-emerald-950/60 rounded-xl p-3.5 border border-emerald-400/30 flex items-center justify-between">
                <div>
                  <div className="text-xs text-emerald-300 font-semibold">3. Deterministic Rules (V1–V9)</div>
                  <div className="text-xs text-emerald-100 mt-0.5">Balanced · Active Accounts · GST Valid · Period Open</div>
                </div>
                <span className="px-2.5 py-1 rounded-md bg-emerald-500 text-slate-950 font-bold text-xs">
                  AUTO_POST
                </span>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Features Grid */}
      <section id="features" className="max-w-7xl mx-auto px-6 py-20">
        <div className="text-center max-w-2xl mx-auto mb-14">
          <h2 className="text-3xl font-bold text-[#0B2545]">Everything a Small Business Finance Team Needs</h2>
          <p className="mt-3 text-slate-600">
            Built for Indian SMEs with ₹ integer-paise accounting, GST split validation, and full auditability.
          </p>
        </div>
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
          {FEATURES.map((f) => {
            const Icon = f.icon
            return (
              <div
                key={f.title}
                className="bg-white rounded-2xl p-6 border border-slate-200 shadow-sm hover:shadow-md transition"
              >
                <div className="w-11 h-11 rounded-xl bg-teal-50 text-[#13A89E] flex items-center justify-center mb-4">
                  <Icon className="w-5 h-5" />
                </div>
                <h3 className="text-lg font-bold text-[#0B2545]">{f.title}</h3>
                <p className="mt-2 text-sm text-slate-600 leading-relaxed">{f.desc}</p>
              </div>
            )
          })}
        </div>
      </section>

      {/* Guardrails Strip */}
      <section id="guardrails" className="bg-white border-y border-slate-200 py-14">
        <div id="architecture" className="max-w-7xl mx-auto px-6 flex flex-col md:flex-row items-center justify-between gap-8">
          <div className="max-w-xl">
            <div className="flex items-center gap-2 text-[#13A89E] font-semibold text-sm mb-2">
              <BarChart3 className="w-4 h-4" /> Ready to explore the live workspace?
            </div>
            <h3 className="text-2xl font-bold text-[#0B2545]">
              Sign in with one click using our pre-configured demo accounts.
            </h3>
            <p className="mt-2 text-sm text-slate-600">
              Includes 11 months of processed books, a raw month ready for live ingestion, 30 Ask-Your-Books
              benchmarks, and full tamper-detection controls.
            </p>
          </div>
          <button
            onClick={onGoLogin}
            className="px-6 py-3.5 rounded-xl bg-[#0B2545] hover:bg-[#153E75] text-white font-semibold shadow-md transition flex items-center gap-2 shrink-0 cursor-pointer"
          >
            Go to Sign In <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </section>

      <footer className="max-w-7xl mx-auto px-6 py-8 flex flex-col sm:flex-row items-center justify-between text-xs text-slate-500">
        <span>© 2026 ReceiptBooks AI · Autonomous Accounting Copilot</span>
        <span>Built with FastAPI · React · SQLite</span>
      </footer>
    </div>
  )
}
