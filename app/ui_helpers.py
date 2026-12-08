"""Shared Streamlit UI helpers, SaaS product CSS theme, header, and DB utilities."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import streamlit as st

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.db import get_connection, get_db_path, get_db_version, get_setting
from core.seed import seed_database


def ensure_seeded() -> None:
    """Ensure the database exists and is initialized."""
    path = get_db_path()
    if not path.exists():
        with st.spinner("Initializing ReceiptBooks AI workspace..."):
            seed_database(path, reset=False)


def get_ui_conn() -> sqlite3.Connection:
    ensure_seeded()
    return get_connection()


def inject_product_css() -> None:
    """Inject polished SaaS product styling across all pages."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

        html, body, [class*="css"] {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
        }

        /* Hide Streamlit's top header bar & Deploy button completely */
        header[data-testid="stHeader"],
        .stAppHeader,
        [data-testid="stToolbar"],
        [data-testid="stAppDeployButton"],
        .stAppDeployButton,
        .stDeployButton,
        #MainMenu,
        footer {
            display: none !important;
        }

        /* Clean top padding with no header bar overlapping */
        [data-testid="stMainBlockContainer"],
        .stMainBlockContainer,
        .block-container {
            padding-top: 1.75rem !important;
            padding-bottom: 2.5rem !important;
            max-width: 1380px;
        }

        /* Sidebar styling */
        section[data-testid="stSidebar"] {
            background: #0B2545;
            border-right: 1px solid #163A66;
        }
        section[data-testid="stSidebar"] * {
            color: #E2E8F0 !important;
        }
        section[data-testid="stSidebar"] a:hover {
            background-color: rgba(19, 168, 158, 0.18) !important;
            border-radius: 8px;
        }

        /* KPI Metric Cards */
        div[data-testid="stMetric"] {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-left: 4px solid #13A89E;
            border-radius: 10px;
            padding: 14px 16px;
            box-shadow: 0 1px 3px rgba(11, 37, 69, 0.06);
            transition: transform 0.15s ease, box-shadow 0.15s ease;
        }
        div[data-testid="stMetric"]:hover {
            transform: translateY(-1px);
            box-shadow: 0 4px 12px rgba(11, 37, 69, 0.09);
        }
        div[data-testid="stMetricLabel"] {
            font-size: 0.78rem !important;
            font-weight: 600 !important;
            color: #64748B !important;
            text-transform: uppercase;
            letter-spacing: 0.03em;
        }
        div[data-testid="stMetricValue"] {
            font-size: 1.45rem !important;
            font-weight: 700 !important;
            color: #0B2545 !important;
        }

        /* Primary buttons */
        button[kind="primary"] {
            background: linear-gradient(135deg, #13A89E 0%, #0E8A82 100%) !important;
            border: none !important;
            border-radius: 8px !important;
            font-weight: 600 !important;
            box-shadow: 0 2px 6px rgba(19, 168, 158, 0.25) !important;
        }
        button[kind="secondary"] {
            border-radius: 8px !important;
            border: 1px solid #CBD5E1 !important;
            font-weight: 500 !important;
        }

        /* Tabs */
        .stTabs [data-baseweb="tab-list"] {
            gap: 8px;
            border-bottom: 1px solid #E2E8F0;
        }
        .stTabs [data-baseweb="tab"] {
            border-radius: 8px 8px 0 0;
            padding: 8px 16px;
            font-weight: 600;
        }
        .stTabs [aria-selected="true"] {
            color: #13A89E !important;
            border-bottom-color: #13A89E !important;
        }

        /* Expanders & Dataframes */
        div[data-testid="stExpander"] {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_header(title: str, purpose: str, how_it_works: str) -> None:
    """Render consistent navy/teal SaaS product header and page title."""
    ensure_seeded()
    inject_product_css()
    conn = get_connection(read_only=True)
    try:
        provider = (get_setting(conn, "LLM_PROVIDER", "mock") or "mock").lower()
        business_name = get_setting(conn, "BUSINESS_NAME", "Small Business Workspace") or "Small Business Workspace"
    finally:
        conn.close()

    if provider == "mock":
        badge_text = "● AI Autopilot · Guardrails Active"
    else:
        badge_text = f"● {provider.title()} AI · Guardrails Active"

    st.markdown(
        f"""
        <div style="background: linear-gradient(100deg, #0B2545 0%, #153E75 100%);
                    padding: 16px 24px; border-radius: 12px; margin-top: 10px; margin-bottom: 18px;
                    box-shadow: 0 4px 14px rgba(11, 37, 69, 0.14);
                    display: flex; justify-content: space-between; align-items: center;">
            <div style="display: flex; align-items: center; gap: 12px;">
                <span style="font-size: 1.5rem;">📒</span>
                <div>
                    <div style="color: #FFFFFF; font-size: 1.25rem; font-weight: 700; line-height: 1.2;">
                        ReceiptBooks AI
                    </div>
                    <div style="color: #94B8D7; font-size: 0.82rem; font-weight: 500;">
                        AI Accounting Copilot · Workspace: {business_name}
                    </div>
                </div>
            </div>
            <span style="background: rgba(19, 168, 158, 0.22); border: 1px solid #13A89E;
                         color: #5EEAD4; padding: 5px 14px;
                         border-radius: 999px; font-size: 0.78rem; font-weight: 600;">
                {badge_text}
            </span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(f"### {title}")
    st.caption(purpose)
    with st.expander("ℹ️ How this module works", expanded=False):
        st.markdown(how_it_works)


def current_db_version() -> int:
    return get_db_version()
