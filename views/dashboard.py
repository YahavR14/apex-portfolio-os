import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from components.cards import hero_card, insight_card
from services.insights_service import generate_portfolio_insights
from services.portfolio_service import get_portfolio_data


# ─────────────────────────────────────────────────────────────
#  SHARED PLOTLY THEME
# ─────────────────────────────────────────────────────────────

_PLOTLY_BASE = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="DM Mono, monospace", color="#3d5068", size=10.5),
    legend=dict(
        bgcolor="rgba(0,0,0,0)",
        bordercolor="rgba(255,255,255,0.07)",
        borderwidth=1,
        font=dict(size=10, color="#7d92a8"),
    ),
)

_PIE_COLORS = [
    "#38bdf8", "#34d399", "#a78bfa",
    "#fbbf24", "#f87171", "#22d3ee",
    "#86efac", "#c4b5fd",
]

_PREVIEW_COLUMNS = ["Ticker", "Market Value", "Unrealized P&L", "Allocation %"]
_MAX_INSIGHTS = 4
_MAX_PREVIEW_ROWS = 5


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


def _pie_layout(fig: go.Figure, height: int = 280) -> None:
    fig.update_traces(
        textposition="inside",
        textinfo="percent+label",
        textfont=dict(family="DM Mono, monospace", size=9.5),
        hovertemplate=(
            "<b>%{label}</b><br>"
            "Value: $%{value:,.2f}<br>"
            "Share: %{percent}<extra></extra>"
        ),
        marker=dict(line=dict(color="#080b11", width=2)),
    )
    fig.update_layout(
        **_PLOTLY_BASE,
        height=height,
        margin=dict(t=8, b=8, l=8, r=8),
        showlegend=False,
    )


def render_dashboard() -> None:
    st.markdown(
        """
        <div class="page-header">
            <div>
                <div class="page-title">Dashboard</div>
                <div class="page-subtitle">Executive summary · allocation · top signals</div>
            </div>
            <div class="page-badge">
                <span class="status-dot"></span>&nbsp;Live
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    portfolio = get_portfolio_data()

    if not portfolio:
        st.info("No portfolio data yet. Add your first transaction in the sidebar.")
        return

    portfolio_value = portfolio["portfolio_value"]
    cash = portfolio["cash"]
    holdings_value = portfolio["holdings_value"]
    total_profit = portfolio["total_profit"]
    total_fees = portfolio["total_fees"]
    holdings = portfolio["holdings"]

    c1, c2, c3, c4 = st.columns(4, gap="small")
    with c1:
        hero_card(
            "Portfolio Value",
            f"${portfolio_value:,.2f}",
            "Total account value",
            accent="blue",
        )
    with c2:
        hero_card(
            "Cash Balance",
            f"${cash:,.2f}",
            "Available buying power",
            accent="green",
        )
    with c3:
        hero_card(
            "Holdings Value",
            f"${holdings_value:,.2f}",
            "Invested capital",
            accent="amber",
        )
    with c4:
        pnl_accent = "green" if total_profit >= 0 else "red"
        pnl_sign = "+" if total_profit >= 0 else ""
        hero_card(
            "Total P&L",
            f"{pnl_sign}${total_profit:,.2f}",
            f"Fees paid: ${total_fees:,.2f}",
            accent=pnl_accent,
        )

    insights = generate_portfolio_insights(portfolio)
    if insights:
        st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Key Signals</div>', unsafe_allow_html=True)
        preview_insights = insights[:_MAX_INSIGHTS]
        left_ins, right_ins = st.columns(2, gap="small")
        for i, insight in enumerate(preview_insights):
            with left_ins if i % 2 == 0 else right_ins:
                insight_card(
                    insight["title"],
                    insight["message"],
                    insight["severity"],
                )

    strategies = ["Long-Term", "Swing Trade", "Cash"]
    strategy_rows = []
    for strat in strategies:
        sp = get_portfolio_data(strat)
        sv = sp["portfolio_value"]
        alloc = (sv / portfolio_value * 100) if portfolio_value > 0 else 0.0
        strategy_rows.append({
            "Strategy": strat,
            "Portfolio Value": sv,
            "Allocation %": alloc,
        })

    df_strategy = pd.DataFrame(strategy_rows)

    asset_rows = []
    for ticker, data in holdings.items():
        if data["shares"] <= 0:
            continue
        asset_rows.append({
            "Asset Class": data.get("asset_class", "Unassigned"),
            "Market Value": data["market_value"],
        })
    if cash > 0:
        asset_rows.append({"Asset Class": "Cash", "Market Value": cash})

    df_asset = pd.DataFrame()
    if asset_rows:
        df_asset = (
            pd.DataFrame(asset_rows)
            .groupby("Asset Class", as_index=False)["Market Value"]
            .sum()
        )

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    left_chart, right_chart = st.columns(2, gap="small")

    with left_chart:
        _panel_start("Strategy Allocation")
        chart_strat = df_strategy[df_strategy["Portfolio Value"] > 0].copy()
        if chart_strat.empty:
            st.caption("No strategy allocation data yet.")
        else:
            fig_s = px.pie(
                chart_strat,
                names="Strategy",
                values="Portfolio Value",
                hole=0.62,
                color_discrete_sequence=_PIE_COLORS,
            )
            _pie_layout(fig_s)
            st.plotly_chart(fig_s, use_container_width=True, config={"displayModeBar": False})
        _panel_end()

    with right_chart:
        _panel_start("Asset Class Allocation")
        if df_asset.empty:
            st.caption("No asset class data yet.")
        else:
            fig_a = px.pie(
                df_asset,
                names="Asset Class",
                values="Market Value",
                hole=0.62,
                color_discrete_sequence=_PIE_COLORS,
            )
            _pie_layout(fig_a)
            st.plotly_chart(fig_a, use_container_width=True, config={"displayModeBar": False})
        _panel_end()

    if not holdings:
        return

    rows = []
    for ticker, data in holdings.items():
        if data["shares"] <= 0:
            continue
        rows.append({
            "Ticker": ticker,
            "Market Value": round(data["market_value"], 2),
            "Unrealized P&L": round(data["unrealized_pnl"], 2),
            "Allocation %": round(data["allocation"], 2),
        })

    if not rows:
        return

    df_holdings = (
        pd.DataFrame(rows)
        .sort_values("Market Value", ascending=False)
        .head(_MAX_PREVIEW_ROWS)
    )

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    total_open = len(rows)
    meta = (
        f"Top {len(df_holdings)} of {total_open} · "
        "see Portfolio for full ledger"
    )
    _panel_start("Holdings Preview", meta=meta)

    styled_holdings = (
        df_holdings[_PREVIEW_COLUMNS]
        .style
        .format({
            "Market Value": "${:,.2f}",
            "Unrealized P&L": "${:,.2f}",
            "Allocation %": "{:.2f}%",
        })
        .map(
            lambda v: "color: #34d399" if isinstance(v, (int, float)) and v > 0
            else ("color: #f87171" if isinstance(v, (int, float)) and v < 0 else ""),
            subset=["Unrealized P&L"],
        )
    )
    st.dataframe(
        styled_holdings,
        use_container_width=True,
        hide_index=True,
        height=min(220, 38 + len(df_holdings) * 35),
    )
    _panel_end()
