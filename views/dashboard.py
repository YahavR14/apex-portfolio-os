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
    plot_bgcolor ="rgba(0,0,0,0)",
    font=dict(family="DM Mono, monospace", color="#3d5068", size=10.5),
    # NOTE: margin is intentionally omitted here so each chart helper
    # can supply its own without causing a duplicate-keyword TypeError.
    legend=dict(
        bgcolor="rgba(0,0,0,0)",
        bordercolor="rgba(255,255,255,0.07)",
        borderwidth=1,
        font=dict(size=10.5, color="#7d92a8"),
    ),
)

_AXIS = dict(
    gridcolor="rgba(255,255,255,0.04)",
    linecolor="rgba(255,255,255,0.07)",
    tickfont=dict(family="DM Mono, monospace", size=10, color="#3d5068"),
    zerolinecolor="rgba(255,255,255,0.04)",
)

_PIE_COLORS = [
    "#38bdf8", "#34d399", "#a78bfa",
    "#fbbf24", "#f87171", "#22d3ee",
    "#86efac", "#c4b5fd",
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


def _pie_layout(fig: go.Figure, height: int = 400) -> None:
    fig.update_traces(
        textposition="inside",
        textinfo="percent+label",
        textfont=dict(family="DM Mono, monospace", size=10.5),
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
        margin=dict(t=10, b=10, l=10, r=10),
    )


# ─────────────────────────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────────────────────────

def render_dashboard() -> None:

    # ── Page header ────────────────────────────────────────
    st.markdown(
        """
        <div class="page-header">
            <div>
                <div class="page-title">Dashboard</div>
                <div class="page-subtitle">Real-time portfolio overview &amp; insights</div>
            </div>
            <div class="page-badge">
                <span class="status-dot"></span>&nbsp;Live
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ── Data load  (business logic — unchanged) ────────────
    portfolio = get_portfolio_data()

    if not portfolio:
        st.info("No portfolio data yet. Add your first transaction in the sidebar.")
        return

    portfolio_value = portfolio["portfolio_value"]
    cash            = portfolio["cash"]
    holdings_value  = portfolio["holdings_value"]
    total_profit    = portfolio["total_profit"]
    total_fees      = portfolio["total_fees"]
    holdings        = portfolio["holdings"]

    # ══════════════════════════════════════════════════════
    # KPI STRIP
    # ══════════════════════════════════════════════════════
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
        pnl_sign   = "+" if total_profit >= 0 else ""
        hero_card(
            "Total P&L",
            f"{pnl_sign}${total_profit:,.2f}",
            f"Fees paid: ${total_fees:,.2f}",
            accent=pnl_accent,
        )

    st.markdown('<div class="gap-md"></div>', unsafe_allow_html=True)

    # ══════════════════════════════════════════════════════
    # PORTFOLIO INSIGHTS  (business logic — unchanged)
    # ══════════════════════════════════════════════════════
    insights = generate_portfolio_insights(portfolio)

    if insights:
        st.markdown('<div class="section-title">Portfolio Insights</div>', unsafe_allow_html=True)
        left_ins, right_ins = st.columns(2, gap="medium")
        for i, insight in enumerate(insights):
            with left_ins if i % 2 == 0 else right_ins:
                insight_card(
                    insight["title"],
                    insight["message"],
                    insight["severity"],
                )
        st.markdown('<div class="gap-md"></div>', unsafe_allow_html=True)

    # ══════════════════════════════════════════════════════
    # STRATEGY DATA  (business logic — unchanged)
    # ══════════════════════════════════════════════════════
    strategies    = ["Long-Term", "Swing Trade", "Cash"]
    strategy_rows = []

    for strat in strategies:
        sp    = get_portfolio_data(strat)
        sv    = sp["portfolio_value"]
        alloc = (sv / portfolio_value * 100) if portfolio_value > 0 else 0.0
        strategy_rows.append({
            "Strategy":       strat,
            "Portfolio Value": sv,
            "Cash":           sp["cash"],
            "Holdings Value": sp["holdings_value"],
            "Profit":         sp["total_profit"],
            "Fees":           sp["total_fees"],
            "Allocation %":   alloc,
        })

    df_strategy = pd.DataFrame(strategy_rows)

    # ══════════════════════════════════════════════════════
    # ASSET CLASS DATA  (business logic — unchanged)
    # ══════════════════════════════════════════════════════
    asset_rows = []
    for ticker, data in holdings.items():
        if data["shares"] <= 0:
            continue
        asset_rows.append({
            "Asset Class":  data.get("asset_class", "Unassigned"),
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

    # ══════════════════════════════════════════════════════
    # ALLOCATION CHARTS
    # ══════════════════════════════════════════════════════
    left_chart, right_chart = st.columns(2, gap="medium")

    with left_chart:
        _panel_start("Strategy Allocation")
        chart_strat = df_strategy[df_strategy["Portfolio Value"] > 0].copy()
        if chart_strat.empty:
            st.info("No strategy allocation data yet.")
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
            st.info("No asset class data yet.")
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

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    # ══════════════════════════════════════════════════════
    # STRATEGY PERFORMANCE TABLE
    # ══════════════════════════════════════════════════════
    _panel_start("Strategy Performance", meta=f"{len(df_strategy)} strategies")

    styled_strategy = (
        df_strategy.style
        .format({
            "Portfolio Value": "${:,.2f}",
            "Cash":            "${:,.2f}",
            "Holdings Value":  "${:,.2f}",
            "Profit":          "${:,.2f}",
            "Fees":            "${:,.2f}",
            "Allocation %":    "{:.2f}%",
        })
        .map(
            lambda v: "color: #34d399" if isinstance(v, (int, float)) and v > 0
                      else ("color: #f87171" if isinstance(v, (int, float)) and v < 0 else ""),
            subset=["Profit"],
        )
    )
    st.dataframe(styled_strategy, use_container_width=True, hide_index=True)
    _panel_end()

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    # ══════════════════════════════════════════════════════
    # HOLDINGS PREVIEW
    # ══════════════════════════════════════════════════════
    if not holdings:
        st.info("No open positions.")
        return

    rows = []
    for ticker, data in holdings.items():
        if data["shares"] <= 0:
            continue
        rows.append({
            "Ticker":         ticker,
            "Asset Class":    data.get("asset_class", "Unassigned"),
            "Shares":         round(data["shares"], 4),
            "Avg Cost":       round(data["avg_cost"], 2),
            "Market Price":   round(data["market_price"], 2),
            "Market Value":   round(data["market_value"], 2),
            "Unrealized P&L": round(data["unrealized_pnl"], 2),
            "Allocation %":   round(data["allocation"], 2),
        })

    if not rows:
        st.info("No open positions.")
        return

    df_holdings = (
        pd.DataFrame(rows)
        .sort_values("Market Value", ascending=False)
    )

    open_count = len(df_holdings)
    _panel_start("Holdings Preview", meta=f"{open_count} open position{'s' if open_count != 1 else ''}")

    styled_holdings = (
        df_holdings.style
        .format({
            "Shares":         "{:,.4f}",
            "Avg Cost":       "${:,.2f}",
            "Market Price":   "${:,.2f}",
            "Market Value":   "${:,.2f}",
            "Unrealized P&L": "${:,.2f}",
            "Allocation %":   "{:.2f}%",
        })
        .map(
            lambda v: "color: #34d399" if isinstance(v, (int, float)) and v > 0
                      else ("color: #f87171" if isinstance(v, (int, float)) and v < 0 else ""),
            subset=["Unrealized P&L"],
        )
    )
    st.dataframe(styled_holdings, use_container_width=True, hide_index=True)
    _panel_end()