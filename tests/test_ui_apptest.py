"""Headless Streamlit AppTest verification for main.py and all 13 pages."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core.db import ROOT_DIR

APP_PAGES = [ROOT_DIR / "app" / "main.py"] + sorted((ROOT_DIR / "app" / "pages").glob("*.py"))


@pytest.mark.parametrize("page_path", APP_PAGES, ids=[p.name for p in APP_PAGES])
def test_streamlit_page_renders_without_exception(page_path: Path):
    at = AppTest.from_file(str(page_path), default_timeout=30)
    at.run()
    assert not at.exception, f"Exception on {page_path.name}: {[e.value for e in at.exception]}"
    assert not at.error, f"Error box on {page_path.name}: {[e.value for e in at.error]}"
