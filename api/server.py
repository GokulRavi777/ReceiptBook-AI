"""FastAPI REST API & SPA server for ReceiptBooks AI."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from api.auth import DEMO_USERS, authenticate_user, get_current_user
from core.anomaly import detect_anomalies
from core.approval import approve_item, bulk_approve_low_risk, list_pending, reject_item
from core.askbooks import SUGGESTION_CHIPS, ask_books
from core.audit import restore_tamper, simulate_tamper, verify_chain
from core.businesscase import compute_business_case
from core.coa import CHART_OF_ACCOUNTS
from core.db import ROOT_DIR, bump_db_version, get_connection, get_db_path, get_setting, set_setting
from core.forecast import run_forecast, run_what_if
from core.ingest import extract_receipt_item, import_bank_csv, load_messages_jsonl
from core.ledger import account_ledger, reverse_entry, trial_balance
from core.period_close import get_close_checklist, lock_period, post_monthly_depreciation, reopen_period
from core.pipeline import process
from core.providers.mock import MockProvider
from core.reconcile import (
    bank_reconciliation_statement,
    confirm_suggestion,
    ignore_bank_line,
    reject_suggestion,
    run_reconciliation,
)
from core.seed import seed_database
from core.statements import (
    balance_sheet,
    cash_flow_statement,
    export_statements_excel,
    financial_ratios,
    income_statement,
)
from core.variance import analyze_variance
from eval.run_eval import RESULTS_DIR, run_full_evaluation

app = FastAPI(title="ReceiptBooks AI API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _ensure_db() -> None:
    path = get_db_path()
    if not path.exists():
        seed_database(path, reset=False)


@app.on_event("startup")
def _on_startup() -> None:
    _ensure_db()


# --- Auth & Workspace Meta ---

class LoginRequest(BaseModel):
    email: str
    password: str


@app.post("/api/auth/login")
def api_login(req: LoginRequest) -> Dict[str, Any]:
    res = authenticate_user(req.email, req.password)
    if not res:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return res


@app.get("/api/auth/demo-accounts")
def api_demo_accounts() -> List[Dict[str, str]]:
    return [
        {"email": email, "password": info["password"], "name": info["name"], "role": info["role"]}
        for email, info in DEMO_USERS.items()
    ]


@app.get("/api/meta")
def api_meta(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    _ensure_db()
    conn = get_connection(read_only=True)
    try:
        return {
            "business_name": get_setting(conn, "BUSINESS_NAME", "Small Business Workspace"),
            "provider": get_setting(conn, "LLM_PROVIDER", "mock"),
            "confidence_threshold": float(get_setting(conn, "CONFIDENCE_THRESHOLD", "0.80") or "0.80"),
            "min_cash_paise": int(get_setting(conn, "MIN_CASH_PAISE", "5000000") or "5000000"),
            "user": user,
            "coa": [
                {"code": a.code, "name": a.name, "type": a.type, "normal_side": a.normal_side}
                for a in CHART_OF_ACCOUNTS
            ],
        }
    finally:
        conn.close()


# --- 01 Command Center ---

@app.get("/api/dashboard")
def api_dashboard(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    _ensure_db()
    conn = get_connection(read_only=True)
    try:
        cash = int(
            conn.execute(
                "SELECT COALESCE(SUM(debit_paise - credit_paise), 0) FROM v_ledger WHERE account_code IN ('1000', '1010')"
            ).fetchone()[0]
        )
        ar = int(
            conn.execute(
                "SELECT COALESCE(SUM(debit_paise - credit_paise), 0) FROM v_ledger WHERE account_code = '1200'"
            ).fetchone()[0]
        )
        ap = int(
            conn.execute(
                "SELECT COALESCE(SUM(credit_paise - debit_paise), 0) FROM v_ledger WHERE account_code = '2000'"
            ).fetchone()[0]
        )
        pending = int(conn.execute("SELECT COUNT(*) FROM approval_queue WHERE status = 'PENDING'").fetchone()[0])
        unrec = int(conn.execute("SELECT COUNT(*) FROM bank_statement_lines WHERE status = 'UNMATCHED'").fetchone()[0])
        posted_count = int(conn.execute("SELECT COUNT(DISTINCT entry_id) FROM ledger WHERE status = 'POSTED'").fetchone()[0])

        pnl_df = pd.read_sql_query("SELECT * FROM v_monthly_pnl ORDER BY month ASC", conn)
        monthly = []
        latest_month = "2026-10"
        month_rev = 0
        month_exp = 0
        if not pnl_df.empty:
            latest_month = str(pnl_df["month"].max())
            for m, grp in pnl_df.groupby("month"):
                rev = int(grp[grp["account_type"] == "Income"]["net_credit_paise"].sum())
                exp = int(grp[grp["account_type"] == "Expense"]["net_debit_paise"].sum())
                monthly.append({"month": m, "revenue_paise": rev, "expense_paise": exp, "profit_paise": rev - exp})
                if m == latest_month:
                    month_rev = rev
                    month_exp = exp

        exp_mix = []
        if not pnl_df.empty:
            em = pnl_df[pnl_df["account_type"] == "Expense"].groupby("account_name")["net_debit_paise"].sum()
            exp_mix = [{"name": str(k), "amount_paise": int(v)} for k, v in em.sort_values(ascending=False).items()]

        cash_rows = conn.execute(
            """
            SELECT entry_date, SUM(debit_paise - credit_paise) AS net_paise
            FROM v_ledger WHERE account_code IN ('1000', '1010')
            GROUP BY entry_date ORDER BY entry_date ASC
            """
        ).fetchall()
        cum = 0
        cash_trend = []
        for r in cash_rows:
            cum += int(r["net_paise"])
            cash_trend.append({"date": r["entry_date"], "balance_paise": cum})

        anom = detect_anomalies(conn)
        nov_raw = int(conn.execute("SELECT COUNT(*) FROM bank_statement_lines WHERE substr(txn_date,1,7) = '2026-11'").fetchone()[0])

        return {
            "kpis": {
                "cash_paise": cash,
                "latest_month": latest_month,
                "month_revenue_paise": month_rev,
                "month_expense_paise": month_exp,
                "month_profit_paise": month_rev - month_exp,
                "ar_paise": ar,
                "ap_paise": ap,
                "pending_approvals": pending,
                "unreconciled_lines": unrec,
                "anomalies": anom["summary"]["flagged_count"],
                "posted_entries": posted_count,
                "months_count": len(monthly),
                "november_processed": nov_raw > 0,
            },
            "monthly_trend": monthly,
            "expense_mix": exp_mix,
            "cash_trend": cash_trend[-90:],
        }
    finally:
        conn.close()


@app.post("/api/pipeline/process-november")
def api_process_november(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    _ensure_db()
    conn = get_connection()
    try:
        mock_dir = ROOT_DIR / "data" / "mock"
        bank_imp = import_bank_csv(conn, mock_dir / "november_bank_statement.csv")
        prov = MockProvider(error_rate=0.0)
        b_res = process(conn, bank_imp["items"], provider=prov)
        msgs = [m for m in load_messages_jsonl(mock_dir / "november_messages.jsonl") if "cash" in m["text"].lower()]
        m_res = process(conn, msgs, provider=prov)
        r_res = run_reconciliation(conn, month="2026-11", auto_apply=True)
        return {
            "bank": b_res["counts"],
            "messages": m_res["counts"],
            "reconciled": {"matched": len(r_res["matched"]), "suggested": len(r_res["suggested"])},
        }
    finally:
        conn.close()


# --- 02 Capture & Post ---

class MessageIngestReq(BaseModel):
    date: str
    text: str
    error_rate: float = 0.0


class SampleReprocessReq(BaseModel):
    error_rate: float = 0.0


@app.post("/api/capture/message")
def api_capture_message(req: MessageIngestReq, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection()
    try:
        res = process(
            conn,
            [{"source": "MESSAGE", "source_ref": f"API-MSG-{req.date}-{hash(req.text)}", "date": req.date, "text": req.text}],
            provider=MockProvider(error_rate=req.error_rate),
        )
        return res
    finally:
        conn.close()


@app.post("/api/capture/november-bank")
def api_capture_nov_bank(req: SampleReprocessReq, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection()
    try:
        nov_path = ROOT_DIR / "data" / "mock" / "november_bank_statement.csv"
        imp = import_bank_csv(conn, nov_path)
        if imp["imported_count"] == 0:
            return {"already_imported": True, "counts": {"total": 0, "auto_posted": 0, "queued": 0, "rejected": 0}, "decisions": []}
        res = process(conn, imp["items"], provider=MockProvider(error_rate=req.error_rate))
        res["already_imported"] = False
        return res
    finally:
        conn.close()


@app.post("/api/capture/reprocess-sample")
def api_capture_sample(req: SampleReprocessReq, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection()
    try:
        nov_path = ROOT_DIR / "data" / "mock" / "november_bank_statement.csv"
        df_nov = pd.read_csv(nov_path).head(15)
        items = [
            {
                "source": "BANK",
                "source_ref": f"SAMPLE-{idx}-{int(req.error_rate * 100)}",
                "date": str(r["date"]),
                "narration": str(r["narration"]),
                "debit_paise": int(round(float(r["debit"]) * 100)),
                "credit_paise": int(round(float(r["credit"]) * 100)),
            }
            for idx, r in df_nov.iterrows()
        ]
        return process(conn, items, provider=MockProvider(error_rate=req.error_rate))
    finally:
        conn.close()


@app.post("/api/capture/csv")
async def api_capture_csv(
    file: UploadFile = File(...),
    error_rate: float = Query(0.0),
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    conn = get_connection()
    try:
        content = (await file.read()).decode("utf-8")
        imp = import_bank_csv(conn, io.StringIO(content))
        return process(conn, imp["items"], provider=MockProvider(error_rate=error_rate))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        conn.close()


@app.get("/api/capture/receipts")
def api_list_receipts(user: Dict[str, Any] = Depends(get_current_user)) -> List[str]:
    r_dir = ROOT_DIR / "data" / "mock" / "receipts"
    return sorted([p.name for p in r_dir.glob("*.png")]) if r_dir.exists() else []


@app.post("/api/capture/receipt/{filename}")
def api_process_receipt(filename: str, error_rate: float = Query(0.0), user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection()
    try:
        item = extract_receipt_item(filename)
        return process(conn, [item], provider=MockProvider(error_rate=error_rate))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        conn.close()


# --- 03 Approval Queue ---

@app.get("/api/approval")
def api_list_approval(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection(read_only=True)
    try:
        pending = list_pending(conn)
        corr = [dict(r) for r in conn.execute("SELECT id, pattern, account_code, created_at FROM corrections ORDER BY id DESC").fetchall()]
        return {"pending": pending, "corrections": corr}
    finally:
        conn.close()


class ApproveReq(BaseModel):
    edited_lines: Optional[List[Dict[str, Any]]] = None
    note: str = ""


class RejectReq(BaseModel):
    note: str = "Rejected by reviewer"


@app.post("/api/approval/{queue_id}/approve")
def api_approve_item(queue_id: int, req: ApproveReq, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection()
    try:
        return approve_item(conn, queue_id, edited_lines=req.edited_lines, note=req.note, actor=user["name"])
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        conn.close()


@app.post("/api/approval/{queue_id}/reject")
def api_reject_item(queue_id: int, req: RejectReq, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection()
    try:
        reject_item(conn, queue_id, note=req.note, actor=user["name"])
        return {"status": "REJECTED", "queue_id": queue_id}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        conn.close()


@app.post("/api/approval/bulk-approve")
def api_bulk_approve(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection()
    try:
        return bulk_approve_low_risk(conn, actor=user["name"])
    finally:
        conn.close()


# --- 04 Ledger & Trial Balance ---

@app.get("/api/ledger/entries")
def api_ledger_entries(
    search: str = "",
    source: str = "ALL",
    month: str = "",
    limit: int = 100,
    user: Dict[str, Any] = Depends(get_current_user),
) -> List[Dict[str, Any]]:
    conn = get_connection(read_only=True)
    try:
        clauses = ["1=1"]
        params: List[Any] = []
        if search.strip():
            clauses.append("LOWER(narration) LIKE ?")
            params.append(f"%{search.strip().lower()}%")
        if source != "ALL":
            clauses.append("source = ?")
            params.append(source)
        if month.strip():
            clauses.append("substr(entry_date, 1, 7) = ?")
            params.append(month.strip())
        params.append(limit)
        rows = conn.execute(
            f"""
            SELECT entry_id AS id, MIN(entry_date) AS entry_date, MIN(narration) AS narration,
                   MIN(source) AS source, MIN(status) AS status, MIN(confidence) AS confidence,
                   MIN(created_by) AS created_by, MIN(ai_reasoning) AS ai_reasoning
            FROM ledger
            WHERE {' AND '.join(clauses)}
            GROUP BY entry_id
            ORDER BY entry_date DESC, entry_id DESC
            LIMIT ?
            """,
            tuple(params),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@app.get("/api/ledger/entries/{entry_id}")
def api_ledger_entry_detail(entry_id: int, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection(read_only=True)
    try:
        rows = conn.execute(
            """
            SELECT l.*, a.name AS account_name
            FROM ledger l JOIN accounts a ON l.account_code = a.code
            WHERE l.entry_id = ?
            ORDER BY l.id ASC
            """,
            (entry_id,),
        ).fetchall()
        if not rows:
            raise HTTPException(status_code=404, detail="Entry not found")
        first = rows[0]
        return {
            "id": first["entry_id"],
            "entry_date": first["entry_date"],
            "narration": first["narration"],
            "source": first["source"],
            "status": first["status"],
            "confidence": first["confidence"],
            "ai_reasoning": first["ai_reasoning"],
            "created_by": first["created_by"],
            "lines": [
                {
                    "account_code": r["account_code"],
                    "name": r["account_name"],
                    "debit_paise": r["debit_paise"],
                    "credit_paise": r["credit_paise"],
                }
                for r in rows
            ],
            "rule_results": json.loads(first["rule_results_json"]) if first["rule_results_json"] else [],
        }
    finally:
        conn.close()


class ReverseReq(BaseModel):
    reason: str


@app.post("/api/ledger/entries/{entry_id}/reverse")
def api_reverse_entry(entry_id: int, req: ReverseReq, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection()
    try:
        rev_id = reverse_entry(conn, entry_id, reason=req.reason, actor=user["name"])
        return {"reversed_entry_id": entry_id, "reversal_entry_id": rev_id}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        conn.close()


@app.get("/api/ledger/account/{code}")
def api_account_ledger(code: str, user: Dict[str, Any] = Depends(get_current_user)) -> List[Dict[str, Any]]:
    conn = get_connection(read_only=True)
    try:
        return account_ledger(conn, code)
    finally:
        conn.close()


@app.get("/api/ledger/trial-balance")
def api_trial_balance(as_of: Optional[str] = None, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection(read_only=True)
    try:
        rows = trial_balance(conn, as_of=as_of or None)
        tot_d = sum(r["total_debit_paise"] for r in rows)
        tot_c = sum(r["total_credit_paise"] for r in rows)
        return {"rows": rows, "total_debit_paise": tot_d, "total_credit_paise": tot_c, "difference_paise": tot_d - tot_c}
    finally:
        conn.close()


# --- 05 Reconciliation ---

@app.get("/api/reconcile")
def api_get_reconcile(month: Optional[str] = None, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection(read_only=True)
    try:
        res = run_reconciliation(conn, month=month or None, auto_apply=False)
        brs = bank_reconciliation_statement(conn)
        res["brs"] = brs
        return res
    finally:
        conn.close()


@app.post("/api/reconcile/run")
def api_run_reconcile(month: Optional[str] = None, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection()
    try:
        res = run_reconciliation(conn, month=month or None, auto_apply=True)
        res["brs"] = bank_reconciliation_statement(conn)
        return res
    finally:
        conn.close()


@app.post("/api/reconcile/{line_id}/confirm")
def api_confirm_rec(line_id: int, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, str]:
    conn = get_connection()
    try:
        confirm_suggestion(conn, line_id, actor=user["name"])
        return {"status": "MATCHED"}
    finally:
        conn.close()


@app.post("/api/reconcile/{line_id}/reject")
def api_reject_rec(line_id: int, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, str]:
    conn = get_connection()
    try:
        reject_suggestion(conn, line_id, actor=user["name"])
        return {"status": "UNMATCHED"}
    finally:
        conn.close()


@app.post("/api/reconcile/{line_id}/ignore")
def api_ignore_rec(line_id: int, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, str]:
    conn = get_connection()
    try:
        ignore_bank_line(conn, line_id, actor=user["name"])
        return {"status": "IGNORED"}
    finally:
        conn.close()


# --- 06 Statements & Ratios ---

@app.get("/api/statements")
def api_statements(
    date_from: str = "2025-12-01",
    date_to: str = "2026-10-31",
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    conn = get_connection(read_only=True)
    try:
        return {
            "income_statement": income_statement(conn, date_from, date_to),
            "balance_sheet": balance_sheet(conn, date_to),
            "cash_flow": cash_flow_statement(conn, date_from, date_to),
            "ratios": financial_ratios(conn, date_from, date_to, date_to),
        }
    finally:
        conn.close()


@app.get("/api/statements/export")
def api_statements_export(
    date_from: str = "2025-12-01",
    date_to: str = "2026-10-31",
    user: Dict[str, Any] = Depends(get_current_user),
) -> Response:
    conn = get_connection(read_only=True)
    try:
        data = export_statements_excel(conn, date_from, date_to, date_to)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename=Financial_Statements_{date_from}_to_{date_to}.xlsx"},
        )
    finally:
        conn.close()


# --- 07 Insights ---

@app.get("/api/insights")
def api_insights(month: str = "2026-10", user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection(read_only=True)
    try:
        return {
            "anomalies": detect_anomalies(conn),
            "variance": analyze_variance(conn, month),
        }
    finally:
        conn.close()


# --- 08 Forecast & What-If ---

class WhatIfReq(BaseModel):
    price_change_pct: float = 0.0
    supplier_delay_days: int = 0
    new_monthly_fixed_cost_inr: float = 0.0
    rent_change_inr: float = 0.0
    one_time_capex_inr: float = 0.0


@app.post("/api/forecast")
def api_forecast(req: WhatIfReq, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection(read_only=True)
    try:
        fc = run_forecast(conn, horizon_days=90)
        wi = run_what_if(
            conn,
            fc,
            price_change_pct=req.price_change_pct,
            supplier_delay_days=req.supplier_delay_days,
            new_monthly_fixed_cost_paise=int(round(req.new_monthly_fixed_cost_inr * 100)),
            rent_change_paise=int(round(req.rent_change_inr * 100)),
            one_time_capex_paise=int(round(req.one_time_capex_inr * 100)),
        )
        return {"forecast": fc, "what_if": wi}
    finally:
        conn.close()


# --- 09 Ask Your Books ---

class AskReq(BaseModel):
    question: str


@app.get("/api/ask/suggestions")
def api_ask_suggestions(user: Dict[str, Any] = Depends(get_current_user)) -> List[str]:
    return SUGGESTION_CHIPS


@app.post("/api/ask")
def api_ask(req: AskReq, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection(read_only=True)
    try:
        return ask_books(conn, req.question, db_path=get_db_path())
    finally:
        conn.close()


# --- 10 Period Close & Audit ---

@app.get("/api/close/{month}")
def api_close_checklist(month: str, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection(read_only=True)
    try:
        chk = get_close_checklist(conn, month)
        audit_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT id, ts, actor, action, entity, entity_id, substr(hash, 1, 16) || '...' AS hash_prefix "
                "FROM audit_log ORDER BY id DESC LIMIT 30"
            ).fetchall()
        ]
        return {"checklist": chk, "audit_rows": audit_rows}
    finally:
        conn.close()


@app.post("/api/close/{month}/depreciation")
def api_post_dep(month: str, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection()
    try:
        eid = post_monthly_depreciation(conn, month, actor=user["name"])
        return {"entry_id": eid}
    finally:
        conn.close()


@app.post("/api/close/{month}/lock")
def api_lock_period(month: str, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, str]:
    conn = get_connection()
    try:
        lock_period(conn, month, actor=user["name"])
        return {"status": "CLOSED"}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        conn.close()


class ReopenReq(BaseModel):
    reason: str


@app.post("/api/close/{month}/reopen")
def api_reopen_period(month: str, req: ReopenReq, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, str]:
    conn = get_connection()
    try:
        reopen_period(conn, month, req.reason, actor=user["name"])
        return {"status": "OPEN"}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        conn.close()


@app.post("/api/audit/verify")
def api_audit_verify(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection(read_only=True)
    try:
        return verify_chain(conn)
    finally:
        conn.close()


@app.post("/api/audit/tamper")
def api_audit_tamper(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection()
    try:
        return simulate_tamper(conn)
    finally:
        conn.close()


@app.post("/api/audit/restore")
def api_audit_restore(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, bool]:
    conn = get_connection()
    try:
        return {"restored": restore_tamper(conn)}
    finally:
        conn.close()


# --- 11 Evaluation ---

@app.get("/api/evaluation")
def api_get_eval(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    p = RESULTS_DIR / "eval_report.json"
    if not p.exists():
        return run_full_evaluation(get_db_path())
    return json.loads(p.read_text(encoding="utf-8"))


@app.post("/api/evaluation/run")
def api_run_eval(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return run_full_evaluation(get_db_path())


# --- 12 Business Case ---

class BusinessCaseReq(BaseModel):
    starter_price_inr: float = 299.0
    pro_price_inr: float = 799.0
    pro_mix_pct: float = 25.0
    variable_cost_inr: float = 60.0
    fixed_cost_monthly_inr: float = 20000.0
    cac_inr: float = 600.0
    monthly_churn_pct: float = 4.0
    monthly_new_users_base: int = 18


@app.post("/api/business-case")
def api_business_case(req: BusinessCaseReq, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return compute_business_case(**req.model_dump())


# --- 13 Settings ---

class SettingsReq(BaseModel):
    business_name: str
    llm_provider: str
    confidence_threshold: float
    min_cash_paise: int
    gst_sales_rate: float
    gst_raw_rate: float
    gst_std_rate: float


@app.get("/api/settings")
def api_get_settings(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    conn = get_connection(read_only=True)
    try:
        return {
            "business_name": get_setting(conn, "BUSINESS_NAME", "Small Business Workspace"),
            "llm_provider": get_setting(conn, "LLM_PROVIDER", "mock"),
            "confidence_threshold": float(get_setting(conn, "CONFIDENCE_THRESHOLD", "0.80") or "0.80"),
            "min_cash_paise": int(get_setting(conn, "MIN_CASH_PAISE", "5000000") or "5000000"),
            "gst_sales_rate": float(get_setting(conn, "GST_SALES_RATE", "0.05") or "0.05"),
            "gst_raw_rate": float(get_setting(conn, "GST_RAW_RATE", "0.05") or "0.05"),
            "gst_std_rate": float(get_setting(conn, "GST_STD_RATE", "0.18") or "0.18"),
        }
    finally:
        conn.close()


@app.post("/api/settings")
def api_save_settings(req: SettingsReq, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, str]:
    conn = get_connection()
    try:
        set_setting(conn, "BUSINESS_NAME", req.business_name.strip() or "Small Business Workspace")
        set_setting(conn, "LLM_PROVIDER", req.llm_provider)
        set_setting(conn, "CONFIDENCE_THRESHOLD", f"{req.confidence_threshold:.2f}")
        set_setting(conn, "MIN_CASH_PAISE", str(req.min_cash_paise))
        set_setting(conn, "GST_SALES_RATE", f"{req.gst_sales_rate:.2f}")
        set_setting(conn, "GST_RAW_RATE", f"{req.gst_raw_rate:.2f}")
        set_setting(conn, "GST_STD_RATE", f"{req.gst_std_rate:.2f}")
        bump_db_version(conn)
        conn.commit()
        return {"status": "SAVED"}
    finally:
        conn.close()


@app.post("/api/workspace/reset")
def api_reset_workspace(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return seed_database(get_db_path(), reset=True)


# --- Static React SPA serving ---

FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str) -> FileResponse:
        target = FRONTEND_DIST / full_path
        if full_path and target.exists() and target.is_file():
            return FileResponse(str(target))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
