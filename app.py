"""SentinelLens Streamlit dashboard entry point.

Run from the project root:

    streamlit run app.py
"""

from __future__ import annotations

from src.dashboard.ui import render_dashboard

render_dashboard()
