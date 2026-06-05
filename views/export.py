import pandas as pd
import streamlit as st

from database.database import (
    fetch_snapshots,
    fetch_transactions,
    fetch_watchlist,
)
from services.portfolio_service import get_portfolio_data


def _render_page_header() -> None:
    st.markdown(
        """
        <div class="page-header">
            <div>
                <div class="page-title">Export</div>
                <div class="page-subtitle">Data utility center · CSV downloads · backup &amp; reporting</div>
            </div>
            <div class="page-badge">
                <span class="status-dot"></span>&nbsp;CSV
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _export_card(
    title: str,
    description: str,
    meta: str,
    label: str,
    data: bytes,
    file_name: str,
    *,
    disabled: bool = False,
) -> None:
    st.markdown(
        f"""
        <div class="export-card">
            <div class="export-card-header">
                <div class="export-card-title">{title}</div>
                <div class="export-card-meta">{meta}</div>
            </div>
            <div class="export-card-desc">{description}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.download_button(
        label=label,
        data=data,
        file_name=file_name,
        mime="text/csv",
        use_container_width=True,
        disabled=disabled,
    )


def _build_transactions_df(transactions: list) -> pd.DataFrame:
    rows = []
    for tx in transactions:
        rows.append({
            "ID": tx[0],
            "Type": tx[1],
            "Ticker": tx[2],
            "Shares": tx[3],
            "Price": tx[4],
            "Currency": tx[5],
            "FX Rate": tx[6],
            "Original Amount": tx[7],
            "USD Amount": tx[8],
            "Fee": tx[9],
            "Fee Currency": tx[10],
            "Fee USD": tx[11],
            "Cost Basis": tx[12],
            "Date": tx[13],
            "Strategy": tx[14] if len(tx) > 14 and tx[14] else "Unassigned",
            "Asset Class": tx[15] if len(tx) > 15 and tx[15] else "Unassigned",
        })
    return pd.DataFrame(rows)


def _build_holdings_df(portfolio: dict) -> pd.DataFrame:
    rows = []
    for ticker, data in portfolio["holdings"].items():
        if data["shares"] <= 0:
            continue
        rows.append({
            "Ticker": ticker,
            "Asset Class": data.get("asset_class", "Unassigned"),
            "Shares": data["shares"],
            "Avg Cost": data["avg_cost"],
            "Market Price": data["market_price"],
            "Market Value": data["market_value"],
            "Unrealized PnL": data["unrealized_pnl"],
            "Allocation %": data["allocation"],
        })
    return pd.DataFrame(rows)


def _build_strategy_df(portfolio_value: float) -> pd.DataFrame:
    strategies = ["Long-Term", "Swing Trade", "Cash"]
    rows = []
    for strategy in strategies:
        sp = get_portfolio_data(strategy)
        allocation = 0.0
        if portfolio_value > 0:
            allocation = (sp["portfolio_value"] / portfolio_value) * 100
        rows.append({
            "Strategy": strategy,
            "Portfolio Value": sp["portfolio_value"],
            "Cash": sp["cash"],
            "Holdings Value": sp["holdings_value"],
            "Total Profit": sp["total_profit"],
            "Total Fees": sp["total_fees"],
            "Allocation %": allocation,
        })
    return pd.DataFrame(rows)


def render_export() -> None:
    _render_page_header()

    transactions = fetch_transactions()
    portfolio = get_portfolio_data()
    portfolio_value = portfolio["portfolio_value"]

    df_transactions = _build_transactions_df(transactions) if transactions else pd.DataFrame()
    df_holdings = _build_holdings_df(portfolio)
    df_strategy = _build_strategy_df(portfolio_value)

    snapshots = fetch_snapshots()
    df_snapshots = pd.DataFrame(snapshots) if snapshots else pd.DataFrame()

    watchlist = fetch_watchlist()
    df_watchlist = pd.DataFrame(watchlist) if watchlist else pd.DataFrame()

    st.markdown('<div class="section-title">Available Exports</div>', unsafe_allow_html=True)

    row1_l, row1_r = st.columns(2, gap="small")
    with row1_l:
        if df_transactions.empty:
            _export_card(
                "Transactions",
                "Full trade and cash-flow history.",
                "0 records",
                "Download Transactions CSV",
                b"",
                "transactions.csv",
                disabled=True,
            )
            st.caption("No transactions to export.")
        else:
            _export_card(
                "Transactions",
                "Full trade and cash-flow history.",
                f"{len(df_transactions)} records",
                "Download Transactions CSV",
                df_transactions.to_csv(index=False).encode("utf-8"),
                "transactions.csv",
            )

    with row1_r:
        if df_holdings.empty:
            _export_card(
                "Holdings",
                "Current positions, weights, and unrealized P&L.",
                "0 positions",
                "Download Holdings CSV",
                b"",
                "holdings.csv",
                disabled=True,
            )
            st.caption("No holdings to export.")
        else:
            _export_card(
                "Holdings",
                "Current positions, weights, and unrealized P&L.",
                f"{len(df_holdings)} positions",
                "Download Holdings CSV",
                df_holdings.to_csv(index=False).encode("utf-8"),
                "holdings.csv",
            )

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    row2_l, row2_r = st.columns(2, gap="small")
    with row2_l:
        _export_card(
            "Strategy Breakdown",
            "Allocation and P&L by strategy sleeve.",
            f"{len(df_strategy)} strategies",
            "Download Strategy Breakdown CSV",
            df_strategy.to_csv(index=False).encode("utf-8"),
            "strategy_breakdown.csv",
        )

    with row2_r:
        if df_snapshots.empty:
            _export_card(
                "Portfolio Snapshots",
                "Daily portfolio value history for analytics.",
                "0 snapshots",
                "Download Snapshots CSV",
                b"",
                "portfolio_snapshots.csv",
                disabled=True,
            )
            st.caption("No snapshots to export.")
        else:
            _export_card(
                "Portfolio Snapshots",
                "Daily portfolio value history for analytics.",
                f"{len(df_snapshots)} snapshots",
                "Download Snapshots CSV",
                df_snapshots.to_csv(index=False).encode("utf-8"),
                "portfolio_snapshots.csv",
            )

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    row3_l, row3_r = st.columns(2, gap="small")
    with row3_r:
        st.markdown(
            """
            <div class="export-card">
                <div class="export-card-header">
                    <div class="export-card-title">Export Notes</div>
                </div>
                <div class="export-card-desc">
                    Files are UTF-8 CSV. Use Excel or Google Sheets for offline
                    analysis, reporting, or backup workflows.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with row3_l:
        if df_watchlist.empty:
            _export_card(
                "Watchlist",
                "Tracked symbols from the market scanner.",
                "0 tickers",
                "Download Watchlist CSV",
                b"",
                "watchlist.csv",
                disabled=True,
            )
            st.caption("No watchlist data to export.")
        else:
            _export_card(
                "Watchlist",
                "Tracked symbols from the market scanner.",
                f"{len(df_watchlist)} tickers",
                "Download Watchlist CSV",
                df_watchlist.to_csv(index=False).encode("utf-8"),
                "watchlist.csv",
            )
