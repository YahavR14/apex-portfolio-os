import pandas as pd
import streamlit as st

from database.database import (
    add_watchlist_ticker,
    delete_watchlist_ticker,
    fetch_watchlist,
)
from services.market_data_service import get_watchlist_market_data


_SORT_OPTIONS = {
    "Ticker (A→Z)": ("Ticker", True),
    "Daily Change % (High→Low)": ("Daily Change %", False),
    "Market Cap (High→Low)": ("Market Cap", False),
    "Volume (High→Low)": ("Volume", False),
}

_DISPLAY_COLUMNS = [
    "Ticker",
    "Signal",
    "Price",
    "Daily Change %",
    "Volume",
    "Market Cap",
    "52W High",
    "52W Low",
]


def _panel_start(title: str, meta: str = "") -> None:
    meta_html = f'<span class="panel-meta">{meta}</span>' if meta else ""
    st.markdown(
        f"""
        <div class="glass-panel">
            <div class="panel-header">
                <div class="panel-title">{title}</div>
                {meta_html}
            </div>
        """,
        unsafe_allow_html=True,
    )


def _panel_end() -> None:
    st.markdown("</div>", unsafe_allow_html=True)


def _render_page_header() -> None:
    st.markdown(
        """
        <div class="page-header">
            <div>
                <div class="page-title">Watchlist</div>
                <div class="page-subtitle">Market scanner · live prices · relative movement</div>
            </div>
            <div class="page-badge">
                <span class="status-dot"></span>&nbsp;Live
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def format_market_cap(value: float) -> str:
    if value >= 1_000_000_000_000:
        return f"${value / 1_000_000_000_000:.2f}T"
    if value >= 1_000_000_000:
        return f"${value / 1_000_000_000:.2f}B"
    if value >= 1_000_000:
        return f"${value / 1_000_000:.2f}M"
    if value > 0:
        return f"${value:,.0f}"
    return "N/A"


def _derive_signal(row: pd.Series) -> str:
    status = row.get("Status", "OK")
    price = row.get("Price", 0.0)
    change = row.get("Daily Change %", 0.0)
    high_52 = row.get("52W High", 0.0)
    low_52 = row.get("52W Low", 0.0)

    if status in ("No Data", "Error") or (price <= 0 and high_52 <= 0):
        return "No Data"

    tags = []
    if change > 0:
        tags.append("Gainer")
    elif change < 0:
        tags.append("Loser")

    if high_52 > 0 and price >= high_52 * 0.95:
        tags.append("Near 52W High")
    if low_52 > 0 and price <= low_52 * 1.05:
        tags.append("Near 52W Low")

    return " · ".join(tags) if tags else "—"


def _apply_sort(df: pd.DataFrame, sort_key: str) -> pd.DataFrame:
    column, ascending = _SORT_OPTIONS[sort_key]
    return df.sort_values(column, ascending=ascending, na_position="last").reset_index(drop=True)


def _style_scanner_df(df: pd.DataFrame):
    def color_change(val):
        if isinstance(val, (int, float)) and val > 0:
            return "color: #34d399; font-weight: 600"
        if isinstance(val, (int, float)) and val < 0:
            return "color: #f87171; font-weight: 600"
        return ""

    def color_signal(val):
        if not isinstance(val, str):
            return ""
        if "No Data" in val:
            return "color: #7d92a8"
        if "Gainer" in val or "Near 52W High" in val:
            return "color: #34d399"
        if "Loser" in val or "Near 52W Low" in val:
            return "color: #f87171"
        return "color: #38bdf8"

    return (
        df.style
        .format({
            "Price": "${:,.2f}",
            "Daily Change %": "{:+.2f}%",
            "Volume": "{:,.0f}",
            "Market Cap": lambda v: v if isinstance(v, str) else format_market_cap(v),
            "52W High": "${:,.2f}",
            "52W Low": "${:,.2f}",
        })
        .map(color_change, subset=["Daily Change %"])
        .map(color_signal, subset=["Signal"])
    )


def render_watchlist() -> None:
    _render_page_header()

    add_col, add_btn = st.columns([4, 1], gap="small")
    with add_col:
        ticker = st.text_input(
            "Add ticker",
            placeholder="AAPL · MSFT · NVDA · VOO · IBIT",
            label_visibility="collapsed",
        ).strip().upper()
    with add_btn:
        st.markdown('<div style="height:4px"></div>', unsafe_allow_html=True)
        if st.button("Add", use_container_width=True):
            if ticker:
                add_watchlist_ticker(ticker)
                st.success(f"{ticker} added.")
                st.rerun()
            else:
                st.warning("Enter a ticker symbol.")

    rows = fetch_watchlist()
    if not rows:
        st.info("No tickers in watchlist yet.")
        return

    tickers = [row[1] for row in rows]

    with st.spinner("Fetching live market data..."):
        market_rows = [get_watchlist_market_data(symbol) for symbol in tickers]

    df = pd.DataFrame(market_rows)
    df["Signal"] = df.apply(_derive_signal, axis=1)

    gainers = df[df["Daily Change %"] > 0]
    losers = df[df["Daily Change %"] < 0]
    avg_change = df["Daily Change %"].mean() if not df.empty else 0.0

    m1, m2, m3, m4 = st.columns(4, gap="small")
    m1.metric("Tracked", len(df))
    m2.metric("Gainers", len(gainers))
    m3.metric("Losers", len(losers))
    m4.metric("Avg Move", f"{avg_change:+.2f}%")

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    sort_col, _ = st.columns([2, 3], gap="small")
    with sort_col:
        sort_by = st.selectbox(
            "Sort by",
            list(_SORT_OPTIONS.keys()),
            label_visibility="collapsed",
        )

    sorted_df = _apply_sort(df, sort_by)
    display_df = sorted_df[_DISPLAY_COLUMNS].copy()
    display_df["Market Cap"] = display_df["Market Cap"].apply(format_market_cap)

    _panel_start("Market Scanner", meta=f"{len(display_df)} symbols")
    st.dataframe(
        _style_scanner_df(display_df),
        use_container_width=True,
        hide_index=True,
        height=min(420, 38 + len(display_df) * 35),
    )
    _panel_end()

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    _panel_start("Manage Watchlist")
    rm_col, rm_btn = st.columns([4, 1], gap="small")
    with rm_col:
        ticker_to_delete = st.selectbox(
            "Ticker to remove",
            tickers,
            label_visibility="collapsed",
        )
    with rm_btn:
        st.markdown('<div style="height:4px"></div>', unsafe_allow_html=True)
        if st.button("Remove", use_container_width=True):
            delete_watchlist_ticker(ticker_to_delete)
            st.success(f"{ticker_to_delete} removed.")
            st.rerun()
    _panel_end()
