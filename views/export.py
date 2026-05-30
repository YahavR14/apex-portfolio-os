import pandas as pd
import streamlit as st

from database.database import (
    fetch_transactions,
    fetch_snapshots,
    fetch_watchlist,
)
from services.portfolio_service import get_portfolio_data


def render_export():

    st.markdown("## ⬇️ Export Center")

    st.caption(
        "Download your portfolio data for backup, Excel analysis, or reporting."
    )

    st.divider()

    st.markdown("### Transactions")

    transactions = fetch_transactions()

    if transactions:
        transaction_rows = []

        for tx in transactions:
            transaction_rows.append({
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

        df_transactions = pd.DataFrame(transaction_rows)

        st.download_button(
            label="Download Transactions CSV",
            data=df_transactions.to_csv(index=False).encode("utf-8"),
            file_name="transactions.csv",
            mime="text/csv",
            use_container_width=True,
        )
    else:
        st.info("No transactions to export.")

    st.divider()

    st.markdown("### Holdings")

    portfolio = get_portfolio_data()
    holdings = portfolio["holdings"]

    holdings_rows = []

    for ticker, data in holdings.items():
        if data["shares"] <= 0:
            continue

        holdings_rows.append({
            "Ticker": ticker,
            "Asset Class": data.get("asset_class", "Unassigned"),
            "Shares": data["shares"],
            "Avg Cost": data["avg_cost"],
            "Market Price": data["market_price"],
            "Market Value": data["market_value"],
            "Unrealized PnL": data["unrealized_pnl"],
            "Allocation %": data["allocation"],
        })

    if holdings_rows:
        df_holdings = pd.DataFrame(holdings_rows)

        st.download_button(
            label="Download Holdings CSV",
            data=df_holdings.to_csv(index=False).encode("utf-8"),
            file_name="holdings.csv",
            mime="text/csv",
            use_container_width=True,
        )
    else:
        st.info("No holdings to export.")

    st.divider()

    st.markdown("### Strategy Breakdown")

    strategies = ["Long-Term", "Swing Trade", "Cash"]
    portfolio_value = portfolio["portfolio_value"]

    strategy_rows = []

    for strategy in strategies:
        strategy_portfolio = get_portfolio_data(strategy)

        allocation = 0

        if portfolio_value > 0:
            allocation = (
                strategy_portfolio["portfolio_value"] / portfolio_value
            ) * 100

        strategy_rows.append({
            "Strategy": strategy,
            "Portfolio Value": strategy_portfolio["portfolio_value"],
            "Cash": strategy_portfolio["cash"],
            "Holdings Value": strategy_portfolio["holdings_value"],
            "Total Profit": strategy_portfolio["total_profit"],
            "Total Fees": strategy_portfolio["total_fees"],
            "Allocation %": allocation,
        })

    df_strategy = pd.DataFrame(strategy_rows)

    st.download_button(
        label="Download Strategy Breakdown CSV",
        data=df_strategy.to_csv(index=False).encode("utf-8"),
        file_name="strategy_breakdown.csv",
        mime="text/csv",
        use_container_width=True,
    )

    st.divider()

    st.markdown("### Portfolio Snapshots")

    snapshots = fetch_snapshots()

    if snapshots:
        df_snapshots = pd.DataFrame(snapshots)

        st.download_button(
            label="Download Snapshots CSV",
            data=df_snapshots.to_csv(index=False).encode("utf-8"),
            file_name="portfolio_snapshots.csv",
            mime="text/csv",
            use_container_width=True,
        )
    else:
        st.info("No snapshots to export.")

    st.divider()

    st.markdown("### Watchlist")

    watchlist = fetch_watchlist()

    if watchlist:
        df_watchlist = pd.DataFrame(watchlist)

        st.download_button(
            label="Download Watchlist CSV",
            data=df_watchlist.to_csv(index=False).encode("utf-8"),
            file_name="watchlist.csv",
            mime="text/csv",
            use_container_width=True,
        )
    else:
        st.info("No watchlist data to export.")