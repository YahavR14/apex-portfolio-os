import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from database.database import fetch_transactions
from services.portfolio_service import get_portfolio_data


def get_available_strategies():

    transactions = fetch_transactions()
    strategies = set()

    for tx in transactions:
        if len(tx) > 14 and tx[14]:
            strategies.add(tx[14])

    return ["All"] + sorted(strategies)


def render_portfolio():

    st.markdown("## 💼 Portfolio")

    selected_strategy = st.selectbox(
        "Filter by Strategy",
        get_available_strategies(),
    )

    portfolio = get_portfolio_data(selected_strategy)
    holdings = portfolio["holdings"]

    if not holdings:
        st.info("No holdings yet.")
        return

    total_portfolio_value = portfolio["portfolio_value"]
    cash = portfolio["cash"]
    total_unrealized = portfolio["unrealized_profit"]

    rows = []

    for ticker, data in holdings.items():

        if data["shares"] <= 0:
            continue

        rows.append({
            "Ticker": ticker,
            "Asset Class": data.get("asset_class", "Unassigned"),
            "Shares": round(data["shares"], 4),
            "Avg Cost": round(data["avg_cost"], 2),
            "Market Price": round(data["market_price"], 2),
            "Market Value": round(data["market_value"], 2),
            "Unrealized PnL": round(data["unrealized_pnl"], 2),
            "Allocation %": round(data["allocation"], 2),
        })

    if not rows:
        st.info("No open positions.")
        return

    df = pd.DataFrame(rows)

    asset_filter = st.selectbox(
        "Filter by Asset Class",
        ["All"] + sorted(df["Asset Class"].dropna().unique().tolist()),
    )

    if asset_filter != "All":
        df = df[df["Asset Class"] == asset_filter]

    if df.empty:
        st.info("No positions for this asset class.")
        return

    largest_position = df.sort_values(
        "Market Value",
        ascending=False,
    ).iloc[0]["Ticker"]

    cash_ratio = 0

    if total_portfolio_value > 0:
        cash_ratio = (cash / total_portfolio_value) * 100

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Total Holdings", len(df))
    c2.metric("Largest Position", largest_position)
    c3.metric("Unrealized PnL", f"${total_unrealized:,.2f}")
    c4.metric("Cash Ratio", f"{cash_ratio:.2f}%")

    st.divider()

    left, right = st.columns([1, 1])

    with left:
        st.markdown("### Portfolio Allocation")

        allocation_df = df[["Ticker", "Market Value"]].copy()

        if cash > 0 and selected_strategy in ("All", "Cash"):
            allocation_df.loc[len(allocation_df)] = {
                "Ticker": "Cash",
                "Market Value": cash,
            }

        fig_pie = px.pie(
            allocation_df,
            names="Ticker",
            values="Market Value",
            hole=0.58,
        )

        fig_pie.update_traces(
            textposition="inside",
            textinfo="percent+label",
        )

        fig_pie.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color="white"),
            height=430,
        )

        st.plotly_chart(fig_pie, use_container_width=True)

    with right:
        st.markdown("### Asset Class Allocation")

        asset_df = (
            df.groupby("Asset Class", as_index=False)["Market Value"]
            .sum()
            .sort_values("Market Value", ascending=False)
        )

        fig_asset = px.pie(
            asset_df,
            names="Asset Class",
            values="Market Value",
            hole=0.58,
        )

        fig_asset.update_traces(
            textposition="inside",
            textinfo="percent+label",
        )

        fig_asset.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color="white"),
            height=430,
        )

        st.plotly_chart(fig_asset, use_container_width=True)

    st.divider()

    st.markdown("### Position P&L")

    pnl_df = df.sort_values("Unrealized PnL", ascending=True)

    colors = [
        "#00c98d" if value >= 0 else "#ff4b4b"
        for value in pnl_df["Unrealized PnL"]
    ]

    fig_bar = go.Figure(
        go.Bar(
            x=pnl_df["Unrealized PnL"],
            y=pnl_df["Ticker"],
            orientation="h",
            marker_color=colors,
        )
    )

    fig_bar.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="white"),
        height=430,
    )

    st.plotly_chart(fig_bar, use_container_width=True)

    st.divider()

    st.markdown("### Holdings")

    def color_pnl(val):
        if val > 0:
            return "color: #00c98d; font-weight: bold"
        if val < 0:
            return "color: #ff4b4b; font-weight: bold"
        return ""

    styled_df = (
        df.style
        .format({
            "Avg Cost": "${:,.2f}",
            "Market Price": "${:,.2f}",
            "Market Value": "${:,.2f}",
            "Unrealized PnL": "${:,.2f}",
            "Allocation %": "{:.2f}%",
        })
        .map(color_pnl, subset=["Unrealized PnL"])
    )

    st.dataframe(
        styled_df,
        use_container_width=True,
        height=500,
    )