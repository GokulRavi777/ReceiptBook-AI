"""SaaS unit economics & break-even business case model (Section 6.14)."""

from __future__ import annotations

from typing import Any, Dict, List


def compute_business_case(
    starter_price_inr: float = 299.0,
    pro_price_inr: float = 799.0,
    pro_mix_pct: float = 25.0,
    variable_cost_inr: float = 60.0,
    fixed_cost_monthly_inr: float = 20000.0,
    cac_inr: float = 600.0,
    monthly_churn_pct: float = 4.0,
    starting_users: int = 20,
    monthly_new_users_base: int = 18,
) -> Dict[str, Any]:
    """Compute contribution margin, break-even users, payback period, 12-month projections, and sensitivity."""
    pro_share = max(0.0, min(1.0, pro_mix_pct / 100.0))
    blended_arpu = starter_price_inr * (1.0 - pro_share) + pro_price_inr * pro_share
    contribution_margin = blended_arpu - variable_cost_inr
    starter_cm = starter_price_inr - variable_cost_inr

    breakeven_blended = int(round(fixed_cost_monthly_inr / contribution_margin)) if contribution_margin > 0 else 0
    breakeven_starter = int(round(fixed_cost_monthly_inr / starter_cm)) if starter_cm > 0 else 0
    payback_months = round(cac_inr / contribution_margin, 2) if contribution_margin > 0 else 999.0

    # 12-month projections for 3 scenarios: Conservative (0.7x), Base (1.0x), Optimistic (1.4x)
    scenarios: Dict[str, List[Dict[str, Any]]] = {}
    churn_rate = max(0.0, min(0.5, monthly_churn_pct / 100.0))
    for label, mult in [("Conservative", 0.7), ("Base", 1.0), ("Optimistic", 1.4)]:
        users = float(starting_users)
        cum_profit = 0.0
        rows: List[Dict[str, Any]] = []
        for m in range(1, 13):
            new_u = monthly_new_users_base * mult
            churned = users * churn_rate
            users = max(0.0, users - churned + new_u)
            rev = users * blended_arpu
            var_cost = users * variable_cost_inr
            acq_cost = new_u * cac_inr
            ebitda = rev - var_cost - fixed_cost_monthly_inr - acq_cost
            cum_profit += ebitda
            rows.append(
                {
                    "month": m,
                    "users": int(round(users)),
                    "revenue_inr": round(rev, 2),
                    "total_cost_inr": round(var_cost + fixed_cost_monthly_inr + acq_cost, 2),
                    "net_profit_inr": round(ebitda, 2),
                    "cumulative_profit_inr": round(cum_profit, 2),
                }
            )
        scenarios[label] = rows

    # Price-by-variable-cost sensitivity table (break-even users)
    prices = [199, 299, 499, 799, 999]
    var_costs = [30, 60, 100, 150]
    sensitivity: List[Dict[str, Any]] = []
    for p in prices:
        row: Dict[str, Any] = {"Price (INR)": f"₹{p}"}
        for vc in var_costs:
            cm = p - vc
            row[f"Var ₹{vc}"] = int(round(fixed_cost_monthly_inr / cm)) if cm > 0 else None
        sensitivity.append(row)

    return {
        "blended_arpu_inr": round(blended_arpu, 2),
        "contribution_margin_inr": round(contribution_margin, 2),
        "starter_cm_inr": round(starter_cm, 2),
        "breakeven_users_starter": breakeven_starter,
        "breakeven_users_blended": breakeven_blended,
        "payback_months": payback_months,
        "scenarios": scenarios,
        "sensitivity": sensitivity,
    }
