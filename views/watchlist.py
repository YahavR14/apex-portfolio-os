import pandas as pd
import streamlit as st

from database.database import (
    add_watchlist_ticker,
    fetch_watchlist,
    delete_watchlist_ticker,
)
from services.market_data_service import get_watchlist_market_data


def format_market_cap(value):

    if value >= 1_000_000_000_000:
        return f"${value / 1_000_000_000_000:.2f}T"

    if value >= 1_000_000_000:
        return f"${value / 1_000_000_000:.2f}B"

    if value >= 1_000_000:
        return f"${value / 1_000_000:.2f}M"

    if value > 0:
        return f"${value:,.0f}"

    return "N/A"


def render_watchlist():

    st.markdown("## 👀 Professional Watchlist")

    st.caption(
        "Track live market prices, daily movement, volume and market cap."
    )

    st.divider()

    col1, col2 = st.columns([3, 1])

    with col1:

        ticker = st.text_input(
            "Add ticker",
            placeholder="AAPL, MSFT, NVDA, TSLA, VOO, IBIT..."
        ).strip().upper()

    with col2:

        st.markdown("<br>", unsafe_allow_html=True)

        if st.button("Add Ticker", use_container_width=True):

            if ticker:
                add_watchlist_ticker(ticker)
                st.success(f"{ticker} added.")
                st.rerun()

            else:
                st.warning("Please enter a ticker.")

    rows = fetch_watchlist()

    if not rows:
        st.info("No tickers in watchlist yet.")
        return

    tickers = [row[1] for row in rows]

    st.divider()

    # =====================================================
    # MARKET DATA
    # =====================================================

    market_rows = []

    with st.spinner("Fetching live market data..."):

        for ticker_symbol in tickers:
            market_rows.append(
                get_watchlist_market_data(ticker_symbol)
            )

    df = pd.DataFrame(market_rows)

    # =====================================================
    # SUMMARY CARDS
    # =====================================================

    gainers = df[df["Daily Change %"] > 0]
    losers = df[df["Daily Change %"] < 0]

    avg_change = 0.0

    if not df.empty:
        avg_change = df["Daily Change %"].mean()

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Tracked Assets", len(df))

    c2.metric("Gainers", len(gainers))

    c3.metric("Losers", len(losers))

    c4.metric("Avg Daily Move", f"{avg_change:+.2f}%")

    st.divider()

    # =====================================================
    # DISPLAY TABLE
    # =====================================================

    display_df = df.copy()

    display_df["Market Cap"] = display_df["Market Cap"].apply(
        format_market_cap
    )

    def color_change(val):

        if val > 0:
            return "color: #00c98d; font-weight: bold"

        if val < 0:
            return "color: #ff4b4b; font-weight: bold"

        return ""

    styled_df = (
        display_df.style
        .format({
            "Price": "${:,.2f}",
            "Daily Change %": "{:+.2f}%",
            "Volume": "{:,.0f}",
            "52W High": "${:,.2f}",
            "52W Low": "${:,.2f}",
        })
        .map(color_change, subset=["Daily Change %"])
    )

    st.markdown("### Market Watch")

    st.dataframe(
        styled_df,
        use_container_width=True,
        hide_index=True,
        height=520,
    )

    st.divider()

    # =====================================================
    # REMOVE
    # =====================================================

    st.markdown("### Manage Watchlist")

    remove_col1, remove_col2 = st.columns([3, 1])

    with remove_col1:

        ticker_to_delete = st.selectbox(
            "Ticker to remove",
            tickers,
        )

    with remove_col2:

        st.markdown("<br>", unsafe_allow_html=True)

        if st.button(
            "Remove",
            use_container_width=True,
        ):

            delete_watchlist_ticker(ticker_to_delete)
            st.success(f"{ticker_to_delete} removed.")
            st.rerun()