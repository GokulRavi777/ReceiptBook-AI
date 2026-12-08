"""90-day cash flow forecast (SARIMAX with ExponentialSmoothing fallback), backtest, and what-if engine."""

from __future__ import annotations

import sqlite3
import warnings
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.statespace.sarimax import SARIMAX

from core.db import get_setting


def _daily_cash_series(conn: sqlite3.Connection) -> tuple[pd.Series, int]:
    """Return daily net cash flow series (rupees) from 1000+1010 and ending cash balance (paise)."""
    rows = conn.execute(
        """
        SELECT entry_date, SUM(debit_paise - credit_paise) AS net_paise
        FROM ledger
        WHERE account_code IN ('1000', '1010')
          AND status IN ('POSTED', 'REVERSED')
          AND narration NOT LIKE 'Opening Balance%'
        GROUP BY entry_date
        ORDER BY entry_date ASC
        """
    ).fetchall()

    bal_row = conn.execute(
        """
        SELECT COALESCE(SUM(debit_paise - credit_paise), 0) AS bal
        FROM ledger
        WHERE account_code IN ('1000', '1010')
          AND status IN ('POSTED', 'REVERSED')
        """
    ).fetchone()
    ending_cash_paise = int(bal_row["bal"])

    if not rows:
        idx = pd.date_range("2026-09-01", periods=60, freq="D")
        return pd.Series(np.zeros(60), index=idx), ending_cash_paise

    df = pd.DataFrame([dict(r) for r in rows])
    df["entry_date"] = pd.to_datetime(df["entry_date"])
    df["net_rupees"] = df["net_paise"] / 100.0
    full_idx = pd.date_range(df["entry_date"].min(), df["entry_date"].max(), freq="D")
    series = df.set_index("entry_date")["net_rupees"].reindex(full_idx, fill_value=0.0)
    return series, ending_cash_paise


def _fit_and_forecast(
    series: pd.Series,
    horizon: int = 90,
    force_fallback: bool = False,
) -> Dict[str, Any]:
    """Fit SARIMAX(1,0,1)(1,1,1,7) with automatic fallback to ExponentialSmoothing(seasonal_periods=7)."""
    model_used = "SARIMAX(1,0,1)(1,1,1,7)"
    values = series.astype(float)

    if not force_fallback and len(values) >= 28:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                mod = SARIMAX(
                    values,
                    order=(1, 0, 1),
                    seasonal_order=(1, 1, 1, 7),
                    enforce_stationarity=False,
                    enforce_invertibility=False,
                )
                fit = mod.fit(disp=False, maxiter=50)
                fc_80 = fit.get_forecast(steps=horizon).summary_frame(alpha=0.20)
                fc_95 = fit.get_forecast(steps=horizon).summary_frame(alpha=0.05)
                mean = fc_80["mean"].to_numpy()
                l80 = fc_80["mean_ci_lower"].to_numpy()
                u80 = fc_80["mean_ci_upper"].to_numpy()
                l95 = fc_95["mean_ci_lower"].to_numpy()
                u95 = fc_95["mean_ci_upper"].to_numpy()
                return {
                    "model_used": model_used,
                    "mean": mean,
                    "lower_80": np.minimum(l80, mean),
                    "upper_80": np.maximum(u80, mean),
                    "lower_95": np.minimum(l95, np.minimum(l80, mean)),
                    "upper_95": np.maximum(u95, np.maximum(u80, mean)),
                }
        except Exception:
            pass

    # Fallback: ExponentialSmoothing (seasonal_periods=7)
    model_used = "ExponentialSmoothing(seasonal=7)"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            if len(values) >= 14:
                es = ExponentialSmoothing(values, seasonal_periods=7, trend="add", seasonal="add").fit()
                mean = es.forecast(horizon).to_numpy()
                resid_std = float(np.std(es.resid)) if len(es.resid) > 1 else float(np.std(values))
            else:
                raise ValueError("Series too short for seasonal ES")
    except Exception:
        model_used = "SeasonalMeanFallback"
        mean_val = float(np.mean(values)) if len(values) else 0.0
        mean = np.full(horizon, mean_val)
        resid_std = float(np.std(values)) if len(values) > 1 else 1000.0

    resid_std = max(resid_std, 100.0)
    steps = np.sqrt(np.arange(1, horizon + 1))
    l80 = mean - 1.2816 * resid_std * steps * 0.25
    u80 = mean + 1.2816 * resid_std * steps * 0.25
    l95 = mean - 1.9600 * resid_std * steps * 0.25
    u95 = mean + 1.9600 * resid_std * steps * 0.25

    return {
        "model_used": model_used,
        "mean": mean,
        "lower_80": l80,
        "upper_80": u80,
        "lower_95": l95,
        "upper_95": u95,
    }


def _mape_smape(actual: np.ndarray, pred: np.ndarray) -> tuple[float, float]:
    eps = 1.0
    denom_mape = np.maximum(np.abs(actual), eps)
    mape = float(np.mean(np.abs(actual - pred) / denom_mape) * 100.0)
    denom_smape = np.maximum((np.abs(actual) + np.abs(pred)) / 2.0, eps)
    smape = float(np.mean(np.abs(actual - pred) / denom_smape) * 100.0)
    return round(mape, 2), round(smape, 2)


def run_forecast(
    conn: sqlite3.Connection,
    horizon_days: int = 90,
    force_fallback: bool = False,
) -> Dict[str, Any]:
    """Generate 90-day cash flow & balance forecast, MIN_CASH alert, and 30-day backtest."""
    series, ending_cash_paise = _daily_cash_series(conn)
    min_cash_paise = int(get_setting(conn, "MIN_CASH_PAISE", "5000000") or "5000000")

    fc = _fit_and_forecast(series, horizon=horizon_days, force_fallback=force_fallback)
    last_dt = series.index[-1].date()
    dates = [(last_dt + timedelta(days=i + 1)).isoformat() for i in range(horizon_days)]

    # Project cash balance in paise
    bal_mean = []
    bal_l80 = []
    bal_u80 = []
    bal_l95 = []
    bal_u95 = []

    cur_m = ending_cash_paise
    cur_l80 = ending_cash_paise
    cur_u80 = ending_cash_paise
    cur_l95 = ending_cash_paise
    cur_u95 = ending_cash_paise

    first_breach_date: Optional[str] = None
    for i in range(horizon_days):
        cur_m += int(round(fc["mean"][i] * 100))
        cur_l80 += int(round(fc["lower_80"][i] * 100))
        cur_u80 += int(round(fc["upper_80"][i] * 100))
        cur_l95 += int(round(fc["lower_95"][i] * 100))
        cur_u95 += int(round(fc["upper_95"][i] * 100))

        # Ensure monotonic interval ordering
        l95_v = min(cur_l95, cur_l80, cur_m)
        l80_v = min(cur_l80, cur_m)
        u80_v = max(cur_u80, cur_m)
        u95_v = max(cur_u95, u80_v, cur_m)

        bal_mean.append(cur_m)
        bal_l80.append(l80_v)
        bal_u80.append(u80_v)
        bal_l95.append(l95_v)
        bal_u95.append(u95_v)

        if first_breach_date is None and cur_m < min_cash_paise:
            first_breach_date = dates[i]

    # Backtest on last 30 days vs naive baseline (t - 7)
    backtest = {"model_mape": 0.0, "model_smape": 0.0, "naive_mape": 0.0, "naive_smape": 0.0}
    if len(series) >= 45:
        train = series.iloc[:-30]
        test = series.iloc[-30:].to_numpy()
        bt_fc = _fit_and_forecast(train, horizon=30, force_fallback=force_fallback)
        naive_pred = series.iloc[-37:-7].to_numpy()
        m_mape, m_smape = _mape_smape(test, bt_fc["mean"])
        n_mape, n_smape = _mape_smape(test, naive_pred)
        backtest = {
            "model_mape": m_mape,
            "model_smape": m_smape,
            "naive_mape": n_mape,
            "naive_smape": n_smape,
        }

    return {
        "model_used": fc["model_used"],
        "horizon_days": horizon_days,
        "dates": dates,
        "ending_cash_paise": ending_cash_paise,
        "min_cash_paise": min_cash_paise,
        "first_breach_date": first_breach_date,
        "daily_net_flow_paise": [int(round(x * 100)) for x in fc["mean"]],
        "balance_mean_paise": bal_mean,
        "balance_lower_80_paise": bal_l80,
        "balance_upper_80_paise": bal_u80,
        "balance_lower_95_paise": bal_l95,
        "balance_upper_95_paise": bal_u95,
        "backtest": backtest,
    }


def run_what_if(
    conn: sqlite3.Connection,
    base_forecast: Dict[str, Any],
    price_change_pct: float = 0.0,
    elasticity: float = -0.8,
    supplier_delay_days: int = 0,
    new_monthly_fixed_cost_paise: int = 0,
    rent_change_paise: int = 0,
    one_time_capex_paise: int = 0,
) -> Dict[str, Any]:
    """Simulate a 90-day what-if scenario against the base forecast."""
    horizon = base_forecast["horizon_days"]
    dates = base_forecast["dates"]
    base_bal = base_forecast["balance_mean_paise"]

    # Estimate average daily sales & daily supplier outflows from last 30 days
    rev_row = conn.execute(
        """
        SELECT COALESCE(SUM(l.credit_paise - l.debit_paise), 0) AS rev
        FROM ledger l
        JOIN accounts a ON l.account_code = a.code
        WHERE a.type = 'Income' AND l.status IN ('POSTED', 'REVERSED')
          AND l.entry_date >= date((SELECT MAX(entry_date) FROM ledger), '-30 days')
        """
    ).fetchone()
    daily_rev_paise = int(rev_row["rev"]) / 30.0 if rev_row and rev_row["rev"] else 2_200_000.0

    sup_row = conn.execute(
        """
        SELECT COALESCE(SUM(debit_paise - credit_paise), 0) AS sup
        FROM ledger
        WHERE account_code IN ('5000', '5400')
          AND status IN ('POSTED', 'REVERSED')
          AND entry_date >= date((SELECT MAX(entry_date) FROM ledger), '-30 days')
        """
    ).fetchone()
    daily_sup_paise = int(sup_row["sup"]) / 30.0 if sup_row and sup_row["sup"] else 500_000.0

    # Price-volume elasticity effect on revenue
    vol_change = elasticity * (price_change_pct / 100.0)
    rev_multiplier = (1.0 + price_change_pct / 100.0) * (1.0 + vol_change)
    daily_rev_delta = daily_rev_paise * (rev_multiplier - 1.0)

    # Monthly fixed cost + rent delta spread daily
    daily_fixed_delta = (new_monthly_fixed_cost_paise + rent_change_paise) / 30.0

    scenario_bal: List[int] = []
    cur = base_forecast["ending_cash_paise"]
    base_flows = base_forecast["daily_net_flow_paise"]

    for i in range(horizon):
        flow = base_flows[i]
        # Apply revenue delta and fixed cost delta
        flow += int(round(daily_rev_delta - daily_fixed_delta))
        # One-time capex on day 1
        if i == 0 and one_time_capex_paise > 0:
            flow -= one_time_capex_paise
        # Supplier payment delay shifts daily supplier outflows out by supplier_delay_days
        if supplier_delay_days > 0 and i < supplier_delay_days:
            flow += int(round(daily_sup_paise))
        cur += flow
        scenario_bal.append(cur)

    def _metrics(bal_list: List[int]) -> Dict[str, Any]:
        min_v = min(bal_list)
        min_idx = bal_list.index(min_v)
        return {
            "day_30": bal_list[min(29, horizon - 1)],
            "day_60": bal_list[min(59, horizon - 1)],
            "day_90": bal_list[min(89, horizon - 1)],
            "min_balance": min_v,
            "min_balance_date": dates[min_idx],
        }

    m_base = _metrics(base_bal)
    m_scen = _metrics(scenario_bal)
    monthly_profit_delta = int(round((daily_rev_delta - daily_fixed_delta) * 30.0))

    return {
        "dates": dates,
        "base_balance_paise": base_bal,
        "scenario_balance_paise": scenario_bal,
        "base_metrics": m_base,
        "scenario_metrics": m_scen,
        "delta": {
            "day_30": m_scen["day_30"] - m_base["day_30"],
            "day_60": m_scen["day_60"] - m_base["day_60"],
            "day_90": m_scen["day_90"] - m_base["day_90"],
            "min_balance": m_scen["min_balance"] - m_base["min_balance"],
            "monthly_profit_delta": monthly_profit_delta,
        },
    }
