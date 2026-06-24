"""
app.py — entry point
Settings removed from MVP. Navigation owned by render_sidebar().
"""
import streamlit as st

from styles.css import inject_global_css
from database.database import init_database

from views.dashboard    import render_dashboard
from views.portfolio    import render_portfolio
from views.analytics    import render_analytics
from views.watchlist    import render_watchlist
from views.transactions import render_transactions
from views.export       import render_export
from views.imports      import render_imports

from components.sidebar import render_sidebar
from services.analytics_service import save_snapshot

st.set_page_config(
    page_title="Apex Capital · Portfolio",
    page_icon="◈",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_global_css()
init_database()
save_snapshot()

page = render_sidebar()

if page == "Dashboard":
    render_dashboard()
elif page == "Portfolio":
    render_portfolio()
elif page == "Analytics":
    render_analytics()
elif page == "Watchlist":
    render_watchlist()
elif page == "Transactions":
    render_transactions()
elif page == "Export":
    render_export()
elif page == "Import":
    render_imports()