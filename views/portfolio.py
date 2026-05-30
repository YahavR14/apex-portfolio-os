import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from components.cards import hero_card, insight_card
from database.database import fetch_transactions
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


def _pie_layout(fig: go.Figure, height: int = 300) -> None:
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


def _bar_layout(fig: go.Figure, height: int = 280) -> None:
    fig.update_layout(
        **_PLOTLY_BASE,
        height=height,
        margin=dict(t=8, b=8, l=8, r=8),
        xaxis=dict(**_AXIS, title=""),
        yaxis=dict(**_AXIS, title="", automargin=True),
    )


def get_available_strategies() -> list[str]:
    transactions = fetch_transactions()
    strategies = set()
    for tx in transactions:
        if len(tx) > 14 and tx[14]:
            strategies.add(tx[14])
    return ["All"] + sorted(strategies)


def _build_holdings_df(holdings: dict) -> pd.DataFrame:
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
            "Unrealized P&L": round(data["unrealized_pnl"], 2),
            "Allocation %": round(data["allocation"], 2),
        })
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("Market Value", ascending=False)


def _allocation_df(df: pd.DataFrame, cash: float, include_cash: bool) -> pd.DataFrame:
    allocation = df[["Ticker", "Market Value"]].copy()
    if include_cash and cash > 0:
        allocation.loc[len(allocation)] = {"Ticker": "Cash", "Market Value": cash}
    return allocation


def _asset_class_df(df: pd.DataFrame, cash: float, include_cash: bool) -> pd.DataFrame:
    if df.empty:
        asset = pd.DataFrame(columns=["Asset Class", "Market Value"])
    else:
        asset = (
            df.groupby("Asset Class", as_index=False)["Market Value"]
            .sum()
            .sort_values("Market Value", ascending=False)
        )
    if include_cash and cash > 0:
        cash_row = pd.DataFrame([{"Asset Class": "Cash", "Market Value": cash}])
        asset = pd.concat([asset, cash_row], ignore_index=True)
        asset = (
            asset.groupby("Asset Class", as_index=False)["Market Value"]
            .sum()
            .sort_values("Market Value", ascending=False)
        )
    return asset


def _style_holdings_df(df: pd.DataFrame):
    return (
        df.style
        .format({
            "Shares": "{:,.4f}",
            "Avg Cost": "${:,.2f}",
            "Market Price": "${:,.2f}",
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


def _render_page_header() -> None:
    st.markdown(
        """
        <div class="page-header">
            <div>
                <div class="page-title">Portfolio</div>
                <div class="page-subtitle">Holdings terminal · exposure · positions</div>
            </div>
            <div class="page-badge">
                <span class="status-dot"></span>&nbsp;Live
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_kpi_strip(portfolio: dict) -> None:
    total_unrealized = portfolio["unrealized_profit"]
    pnl_accent = "green" if total_unrealized >= 0 else "red"
    pnl_sign = "+" if total_unrealized >= 0 else ""

    c1, c2, c3, c4 = st.columns(4, gap="small")
    with c1:
        hero_card(
            "Portfolio Value",
            f"${portfolio['portfolio_value']:,.2f}",
            "Total account value",
            accent="blue",
        )
    with c2:
        hero_card(
            "Cash Balance",
            f"${portfolio['cash']:,.2f}",
            "Available liquidity",
            accent="green",
        )
    with c3:
        hero_card(
            "Holdings Value",
            f"${portfolio['holdings_value']:,.2f}",
            "Invested capital",
            accent="amber",
        )
    with c4:
        hero_card(
            "Unrealized P&L",
            f"{pnl_sign}${total_unrealized:,.2f}",
            f"Realized: ${portfolio['realized_profit']:,.2f}",
            accent=pnl_accent,
        )


def _render_overview_tab(
    portfolio: dict,
    df: pd.DataFrame,
    cash: float,
    cash_ratio: float,
    include_cash: bool,
) -> None:
    largest = df.iloc[0]["Ticker"] if not df.empty else "—"
    largest_weight = df.iloc[0]["Allocation %"] if not df.empty else 0.0

    m1, m2, m3, m4 = st.columns(4, gap="small")
    m1.metric("Open Positions", len(df))
    m2.metric("Largest Position", largest)
    m3.metric("Top Weight", f"{largest_weight:.1f}%")
    m4.metric("Cash Ratio", f"{cash_ratio:.1f}%")

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    insights = generate_portfolio_insights(portfolio)
    if insights:
        st.markdown('<div class="section-title">Exposure Signals</div>', unsafe_allow_html=True)
        left_ins, right_ins = st.columns(2, gap="small")
        for i, insight in enumerate(insights[:4]):
            with left_ins if i % 2 == 0 else right_ins:
                insight_card(insight["title"], insight["message"], insight["severity"])
        st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    left, right = st.columns(2, gap="small")

    with left:
        _panel_start("Top Winners", meta="Unrealized P&L")
        winners = df.nlargest(3, "Unrealized P&L")[["Ticker", "Unrealized P&L", "Allocation %"]]
        if winners.empty or winners["Unrealized P&L"].max() <= 0:
            st.caption("No positions in profit.")
        else:
            winners = winners[winners["Unrealized P&L"] > 0]
            st.dataframe(
                winners.style.format({
                    "Unrealized P&L": "${:,.2f}",
                    "Allocation %": "{:.2f}%",
                }),
                use_container_width=True,
                hide_index=True,
                height=140,
            )
        _panel_end()

    with right:
        _panel_start("Top Losers", meta="Unrealized P&L")
        losers = df.nsmallest(3, "Unrealized P&L")[["Ticker", "Unrealized P&L", "Allocation %"]]
        if losers.empty or losers["Unrealized P&L"].min() >= 0:
            st.caption("No positions in loss.")
        else:
            losers = losers[losers["Unrealized P&L"] < 0]
            st.dataframe(
                losers.style.format({
                    "Unrealized P&L": "${:,.2f}",
                    "Allocation %": "{:.2f}%",
                }),
                use_container_width=True,
                hide_index=True,
                height=140,
            )
        _panel_end()

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    _panel_start("Position P&L", meta=f"{len(df)} positions")
    pnl_df = df.sort_values("Unrealized P&L", ascending=True)
    colors = [
        "#34d399" if value >= 0 else "#f87171"
        for value in pnl_df["Unrealized P&L"]
    ]
    fig_bar = go.Figure(
        go.Bar(
            x=pnl_df["Unrealized P&L"],
            y=pnl_df["Ticker"],
            orientation="h",
            marker_color=colors,
            hovertemplate="<b>%{y}</b><br>P&L: $%{x:,.2f}<extra></extra>",
        )
    )
    _bar_layout(fig_bar)
    st.plotly_chart(fig_bar, use_container_width=True, config={"displayModeBar": False})
    _panel_end()


def _render_allocation_tab(
    df: pd.DataFrame,
    cash: float,
    include_cash: bool,
) -> None:
    left, right = st.columns(2, gap="small")

    with left:
        _panel_start("Position Allocation")
        alloc = _allocation_df(df, cash, include_cash)
        if alloc.empty:
            st.info("No allocation data.")
        else:
            fig_pie = px.pie(
                alloc,
                names="Ticker",
                values="Market Value",
                hole=0.62,
                color_discrete_sequence=_PIE_COLORS,
            )
            _pie_layout(fig_pie)
            st.plotly_chart(fig_pie, use_container_width=True, config={"displayModeBar": False})
        _panel_end()

    with right:
        _panel_start("Asset Class Exposure")
        asset_df = _asset_class_df(df, cash, include_cash)
        if asset_df.empty:
            st.info("No asset class data.")
        else:
            fig_asset = px.pie(
                asset_df,
                names="Asset Class",
                values="Market Value",
                hole=0.62,
                color_discrete_sequence=_PIE_COLORS,
            )
            _pie_layout(fig_asset)
            st.plotly_chart(fig_asset, use_container_width=True, config={"displayModeBar": False})
        _panel_end()

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    _panel_start("Allocation Breakdown", meta=f"{len(df)} positions")
    breakdown = df[["Ticker", "Asset Class", "Market Value", "Allocation %"]].copy()
    if include_cash and cash > 0:
        total_value = breakdown["Market Value"].sum() + cash
        cash_alloc = (cash / total_value * 100) if total_value > 0 else 0.0
        breakdown = pd.concat([
            breakdown,
            pd.DataFrame([{
                "Ticker": "Cash",
                "Asset Class": "Cash",
                "Market Value": cash,
                "Allocation %": round(cash_alloc, 2),
            }]),
        ], ignore_index=True)
    breakdown = breakdown.sort_values("Market Value", ascending=False)
    st.dataframe(
        breakdown.style.format({
            "Market Value": "${:,.2f}",
            "Allocation %": "{:.2f}%",
        }),
        use_container_width=True,
        hide_index=True,
    )
    _panel_end()


def _render_positions_tab(df: pd.DataFrame) -> None:
    asset_classes = ["All"] + sorted(df["Asset Class"].dropna().unique().tolist())

    fc1, fc2 = st.columns([1, 4], gap="small")
    with fc1:
        asset_filter = st.selectbox(
            "Asset Class",
            asset_classes,
            label_visibility="collapsed",
        )
    with fc2:
        search = st.text_input(
            "Search ticker",
            placeholder="Filter by ticker…",
            label_visibility="collapsed",
        )

    filtered = df.copy()
    if asset_filter != "All":
        filtered = filtered[filtered["Asset Class"] == asset_filter]
    if search.strip():
        filtered = filtered[
            filtered["Ticker"].str.contains(search.strip().upper(), case=False, na=False)
        ]

    if filtered.empty:
        st.info("No positions match the current filters.")
        return

    filtered_value = filtered["Market Value"].sum()
    meta = (
        f"{len(filtered)} position{'s' if len(filtered) != 1 else ''} · "
        f"${filtered_value:,.2f} market value"
    )

    _panel_start("Open Positions", meta=meta)
    st.dataframe(
        _style_holdings_df(filtered),
        use_container_width=True,
        hide_index=True,
        height=min(420, 38 + len(filtered) * 35),
    )
    _panel_end()


def render_portfolio() -> None:
    _render_page_header()

    f1, f2 = st.columns([1, 5], gap="small")
    with f1:
        st.markdown(
            '<div class="section-title" style="margin-bottom:0">Strategy</div>',
            unsafe_allow_html=True,
        )
    with f2:
        selected_strategy = st.selectbox(
            "Filter by Strategy",
            get_available_strategies(),
            label_visibility="collapsed",
        )

    portfolio = get_portfolio_data(selected_strategy)
    holdings = portfolio["holdings"]

    if not holdings:
        st.info("No holdings yet. Add a transaction in the sidebar.")
        return

    df = _build_holdings_df(holdings)
    if df.empty:
        st.info("No open positions.")
        return

    cash = portfolio["cash"]
    total_portfolio_value = portfolio["portfolio_value"]
    include_cash = selected_strategy in ("All", "Cash")
    cash_ratio = (cash / total_portfolio_value * 100) if total_portfolio_value > 0 else 0.0

    _render_kpi_strip(portfolio)
    st.markdown('<div class="gap-md"></div>', unsafe_allow_html=True)

    tab_overview, tab_allocation, tab_positions = st.tabs([
        "Overview",
        "Allocation",
        "Positions",
    ])

    with tab_overview:
        _render_overview_tab(portfolio, df, cash, cash_ratio, include_cash)

    with tab_allocation:
        _render_allocation_tab(df, cash, include_cash)

    with tab_positions:
        _render_positions_tab(df)
