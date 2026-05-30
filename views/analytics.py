import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from components.cards import hero_card, insight_card
from database.database import get_setting
from services.analytics_service import get_analytics
from services.benchmark_service import BENCHMARKS, get_benchmark_comparison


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

_LINE_COLORS = ["#38bdf8", "#34d399", "#a78bfa", "#fbbf24"]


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


def _line_layout(fig: go.Figure, height: int = 280) -> None:
    fig.update_layout(
        **_PLOTLY_BASE,
        height=height,
        margin=dict(t=8, b=8, l=8, r=8),
        xaxis=dict(**_AXIS, title=""),
        yaxis=dict(**_AXIS, title=""),
        hovermode="x unified",
    )


def _area_layout(fig: go.Figure, height: int = 260) -> None:
    fig.update_layout(
        **_PLOTLY_BASE,
        height=height,
        margin=dict(t=8, b=8, l=8, r=8),
        xaxis=dict(**_AXIS, title=""),
        yaxis=dict(**_AXIS, title=""),
    )


def _bar_layout(fig: go.Figure, height: int = 260) -> None:
    fig.update_layout(
        **_PLOTLY_BASE,
        height=height,
        margin=dict(t=8, b=8, l=8, r=8),
        xaxis=dict(**_AXIS, title=""),
        yaxis=dict(**_AXIS, title=""),
        bargap=0.15,
    )


def _render_page_header() -> None:
    st.markdown(
        """
        <div class="page-header">
            <div>
                <div class="page-title">Analytics</div>
                <div class="page-subtitle">Portfolio intelligence · risk · benchmark · strategy</div>
            </div>
            <div class="page-badge">
                <span class="status-dot"></span>&nbsp;Historical
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _overview_interpretation(analytics: dict) -> tuple[str, str, str]:
    cumulative = analytics["cumulative_return"]
    sharpe = analytics["annualized_sharpe"]
    drawdown = analytics["max_drawdown"]

    if cumulative >= 5:
        return_msg = f"Cumulative return of {cumulative:+.2f}% indicates positive portfolio growth over the tracked period."
        return_sev = "success"
    elif cumulative >= 0:
        return_msg = f"Cumulative return of {cumulative:+.2f}% is modestly positive — growth is present but limited."
        return_sev = "info"
    else:
        return_msg = f"Cumulative return of {cumulative:+.2f}% indicates the portfolio is below its starting value."
        return_sev = "danger"

    if sharpe >= 1.0:
        risk_msg = f"Sharpe ratio of {sharpe:.2f} suggests return is compensating for volatility taken."
        risk_sev = "success"
    elif sharpe >= 0:
        risk_msg = f"Sharpe ratio of {sharpe:.2f} indicates modest risk-adjusted performance."
        risk_sev = "info"
    else:
        risk_msg = f"Sharpe ratio of {sharpe:.2f} signals weak risk-adjusted returns."
        risk_sev = "warning"

    if drawdown <= -15:
        dd_msg = f"Max drawdown of {drawdown:+.2f}% reflects significant peak-to-trough decline."
        dd_sev = "danger"
    elif drawdown <= -5:
        dd_msg = f"Max drawdown of {drawdown:+.2f}% shows moderate historical pullback from peak."
        dd_sev = "warning"
    else:
        dd_msg = f"Max drawdown of {drawdown:+.2f}% indicates relatively contained downside over the period."
        dd_sev = "success"

    return (return_msg, return_sev), (risk_msg, risk_sev), (dd_msg, dd_sev)


def _risk_interpretation(analytics: dict) -> tuple[tuple[str, str, str], tuple[str, str, str]]:
    vol = analytics["annualized_volatility"]
    max_dd = analytics["max_drawdown"]

    if vol >= 25:
        vol_msg = f"Annualized volatility of {vol:.2f}% is elevated — daily swings may be pronounced."
        vol_sev = "warning"
    elif vol >= 10:
        vol_msg = f"Annualized volatility of {vol:.2f}% reflects moderate day-to-day movement."
        vol_sev = "info"
    else:
        vol_msg = f"Annualized volatility of {vol:.2f}% suggests relatively stable daily returns."
        vol_sev = "success"

    if max_dd <= -20:
        dd_msg = f"Drawdown reached {max_dd:+.2f}% — recovery from peak required meaningful rebound."
        dd_sev = "danger"
    elif max_dd <= -8:
        dd_msg = f"Drawdown of {max_dd:+.2f}% shows the portfolio experienced a notable correction."
        dd_sev = "warning"
    else:
        dd_msg = f"Drawdown of {max_dd:+.2f}% has remained relatively shallow versus peak value."
        dd_sev = "info"

    return (vol_msg, vol_sev), (dd_msg, dd_sev)


def _benchmark_diagnostic(
    relative: float,
    benchmark_name: str,
    portfolio_return: float,
    benchmark_return: float,
) -> tuple[str, str, str]:
    gap = abs(relative)
    if relative > 1.0:
        msg = (
            f"Portfolio is outperforming {benchmark_name} by {relative:+.2f}% "
            f"(portfolio {portfolio_return:+.2f}% vs benchmark {benchmark_return:+.2f}%)."
        )
        sev = "success"
        title = "Outperformance"
    elif relative > 0:
        msg = (
            f"Portfolio is slightly ahead of {benchmark_name} by {relative:+.2f}% "
            f"— relative edge is narrow."
        )
        sev = "info"
        title = "Marginal Outperformance"
    elif relative > -1.0:
        msg = (
            f"Portfolio is slightly behind {benchmark_name} by {gap:.2f}% "
            f"(portfolio {portfolio_return:+.2f}% vs benchmark {benchmark_return:+.2f}%)."
        )
        sev = "warning"
        title = "Marginal Underperformance"
    else:
        msg = (
            f"Portfolio is underperforming {benchmark_name} by {gap:.2f}% "
            f"(portfolio {portfolio_return:+.2f}% vs benchmark {benchmark_return:+.2f}%)."
        )
        sev = "danger"
        title = "Underperformance"

    return title, msg, sev


def _render_kpi_strip(analytics: dict) -> None:
    cumulative = analytics["cumulative_return"]
    cum_accent = "green" if cumulative >= 0 else "red"

    c1, c2, c3, c4 = st.columns(4, gap="small")
    with c1:
        hero_card(
            "Cumulative Return",
            f"{cumulative:+.2f}%",
            "Total period growth",
            accent=cum_accent,
        )
    with c2:
        hero_card(
            "Ann. Volatility",
            f"{analytics['annualized_volatility']:.2f}%",
            "252-day annualized",
            accent="amber",
        )
    with c3:
        sharpe = analytics["annualized_sharpe"]
        sharpe_accent = "green" if sharpe >= 1 else ("amber" if sharpe >= 0 else "red")
        hero_card(
            "Ann. Sharpe",
            f"{sharpe:.2f}",
            "Risk-adjusted return",
            accent=sharpe_accent,
        )
    with c4:
        hero_card(
            "Max Drawdown",
            f"{analytics['max_drawdown']:+.2f}%",
            "Peak-to-trough decline",
            accent="red",
        )


def _render_secondary_metrics(analytics: dict) -> None:
    c1, c2, c3, c4 = st.columns(4, gap="small")
    c1.metric("Sortino Ratio", f"{analytics['sortino_ratio']:.2f}")
    c2.metric("Win Rate", f"{analytics['win_rate']:.2f}%")
    c3.metric("Best Day", f"{analytics['best_day']:+.2f}%")
    c4.metric("Worst Day", f"{analytics['worst_day']:+.2f}%")


def _render_overview_tab(analytics: dict, df: pd.DataFrame) -> None:
    _render_kpi_strip(analytics)
    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    _render_secondary_metrics(analytics)
    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    left, right = st.columns(2, gap="small")

    with left:
        _panel_start("Portfolio Value", meta=f"{len(df)} snapshots")
        fig_value = px.line(
            df,
            x="snapshot_date",
            y="portfolio_value",
            markers=True,
        )
        fig_value.update_traces(
            line=dict(color="#38bdf8", width=2),
            marker=dict(size=4),
            hovertemplate="Date: %{x}<br>Value: $%{y:,.2f}<extra></extra>",
        )
        _line_layout(fig_value)
        st.plotly_chart(fig_value, use_container_width=True, config={"displayModeBar": False})
        _panel_end()

    with right:
        _panel_start("Cumulative Return")
        fig_return = px.line(
            df,
            x="snapshot_date",
            y="cumulative_return",
            markers=True,
        )
        fig_return.update_traces(
            line=dict(color="#34d399", width=2),
            marker=dict(size=4),
            hovertemplate="Date: %{x}<br>Return: %{y:+.2f}%<extra></extra>",
        )
        _line_layout(fig_return)
        st.plotly_chart(fig_return, use_container_width=True, config={"displayModeBar": False})
        _panel_end()

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown('<div class="section-title">Period Interpretation</div>', unsafe_allow_html=True)

    return_ins, risk_ins, dd_ins = _overview_interpretation(analytics)
    i1, i2, i3 = st.columns(3, gap="small")
    with i1:
        insight_card("Return Profile", return_ins[0], return_ins[1])
    with i2:
        insight_card("Risk-Adjusted Return", risk_ins[0], risk_ins[1])
    with i3:
        insight_card("Drawdown Context", dd_ins[0], dd_ins[1])


def _render_risk_tab(analytics: dict, df: pd.DataFrame) -> None:
    vol_ins, dd_ins = _risk_interpretation(analytics)
    r1, r2 = st.columns(2, gap="small")
    with r1:
        insight_card("Volatility Read", vol_ins[0], vol_ins[1])
    with r2:
        insight_card("Drawdown Read", dd_ins[0], dd_ins[1])

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    left, right = st.columns(2, gap="small")

    with left:
        _panel_start("Rolling Volatility", meta="7D · 30D")
        volatility_plot_df = df[
            ["snapshot_date", "rolling_volatility_7d", "rolling_volatility_30d"]
        ].melt(id_vars="snapshot_date", var_name="Metric", value_name="Volatility")
        volatility_plot_df["Metric"] = volatility_plot_df["Metric"].map({
            "rolling_volatility_7d": "7D",
            "rolling_volatility_30d": "30D",
        })
        fig_vol = px.line(
            volatility_plot_df,
            x="snapshot_date",
            y="Volatility",
            color="Metric",
            markers=True,
            color_discrete_sequence=_LINE_COLORS,
        )
        fig_vol.update_traces(marker=dict(size=3))
        _line_layout(fig_vol, height=260)
        st.plotly_chart(fig_vol, use_container_width=True, config={"displayModeBar": False})
        _panel_end()

    with right:
        _panel_start("Drawdown", meta="Peak-to-trough %")
        fig_drawdown = px.area(
            df,
            x="snapshot_date",
            y="drawdown",
        )
        fig_drawdown.update_traces(
            fillcolor="rgba(248,113,113,0.18)",
            line=dict(color="#f87171", width=1.5),
            hovertemplate="Date: %{x}<br>Drawdown: %{y:+.2f}%<extra></extra>",
        )
        _area_layout(fig_drawdown)
        st.plotly_chart(fig_drawdown, use_container_width=True, config={"displayModeBar": False})
        _panel_end()

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    _panel_start("Daily Returns", meta=f"{analytics['positive_days']} up · {analytics['negative_days']} down")
    colors = [
        "#34d399" if value >= 0 else "#f87171"
        for value in df["daily_return"]
    ]
    fig_daily = go.Figure(
        go.Bar(
            x=df["snapshot_date"],
            y=df["daily_return"],
            marker_color=colors,
            hovertemplate="Date: %{x}<br>Return: %{y:+.2f}%<extra></extra>",
        )
    )
    _bar_layout(fig_daily)
    st.plotly_chart(fig_daily, use_container_width=True, config={"displayModeBar": False})
    _panel_end()


def _render_benchmark_tab(df: pd.DataFrame) -> None:
    default_benchmark = get_setting("default_benchmark", "S&P 500")
    benchmark_names = list(BENCHMARKS.keys())

    f1, f2 = st.columns([1, 4], gap="small")
    with f1:
        st.markdown(
            '<div class="section-title" style="margin-bottom:0">Benchmark</div>',
            unsafe_allow_html=True,
        )
    with f2:
        selected_benchmark = st.selectbox(
            "Choose benchmark",
            benchmark_names,
            index=benchmark_names.index(default_benchmark)
            if default_benchmark in benchmark_names
            else 0,
            label_visibility="collapsed",
        )

    benchmark_df = get_benchmark_comparison(
        portfolio_df=df,
        benchmark_name=selected_benchmark,
    )

    if benchmark_df is None or benchmark_df.empty:
        st.info("Benchmark data is not available yet.")
        return

    latest_portfolio_return = benchmark_df["portfolio_return"].iloc[-1]
    latest_benchmark_return = benchmark_df["benchmark_return"].iloc[-1]
    relative_performance = benchmark_df["relative_performance"].iloc[-1]

    b1, b2, b3 = st.columns(3, gap="small")
    b1.metric("Portfolio Return", f"{latest_portfolio_return:+.2f}%")
    b2.metric(f"{selected_benchmark} Return", f"{latest_benchmark_return:+.2f}%")
    b3.metric("Relative Performance", f"{relative_performance:+.2f}%")

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    diag_title, diag_msg, diag_sev = _benchmark_diagnostic(
        relative_performance,
        selected_benchmark,
        latest_portfolio_return,
        latest_benchmark_return,
    )
    insight_card(diag_title, diag_msg, diag_sev)

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    left, right = st.columns(2, gap="small")

    with left:
        _panel_start(f"Portfolio vs {selected_benchmark}")
        benchmark_plot_df = benchmark_df[
            ["snapshot_date", "portfolio_return", "benchmark_return"]
        ].rename(columns={
            "portfolio_return": "Portfolio",
            "benchmark_return": selected_benchmark,
        }).melt(
            id_vars="snapshot_date",
            var_name="Asset",
            value_name="Return (%)",
        )
        fig_benchmark = px.line(
            benchmark_plot_df,
            x="snapshot_date",
            y="Return (%)",
            color="Asset",
            markers=True,
            color_discrete_sequence=_LINE_COLORS[:2],
        )
        fig_benchmark.update_traces(marker=dict(size=3))
        _line_layout(fig_benchmark, height=280)
        st.plotly_chart(fig_benchmark, use_container_width=True, config={"displayModeBar": False})
        _panel_end()

    with right:
        _panel_start("Relative Performance", meta="Portfolio minus benchmark")
        fig_relative = px.line(
            benchmark_df,
            x="snapshot_date",
            y="relative_performance",
            markers=True,
        )
        fig_relative.update_traces(
            line=dict(color="#a78bfa", width=2),
            marker=dict(size=4),
            hovertemplate="Date: %{x}<br>Relative: %{y:+.2f}%<extra></extra>",
        )
        _line_layout(fig_relative, height=280)
        st.plotly_chart(fig_relative, use_container_width=True, config={"displayModeBar": False})
        _panel_end()


def _render_strategy_tab(strategy_df: pd.DataFrame) -> None:
    if strategy_df.empty:
        st.info("No strategy performance data yet.")
        return

    _panel_start("Strategy Performance", meta=f"{len(strategy_df)} strategies")
    styled = (
        strategy_df.style
        .format({
            "Portfolio Value": "${:,.2f}",
            "Cash": "${:,.2f}",
            "Holdings Value": "${:,.2f}",
            "Total Profit": "${:,.2f}",
            "Fees": "${:,.2f}",
            "Allocation %": "{:.2f}%",
        })
        .map(
            lambda v: "color: #34d399" if isinstance(v, (int, float)) and v > 0
            else ("color: #f87171" if isinstance(v, (int, float)) and v < 0 else ""),
            subset=["Total Profit"],
        )
    )
    st.dataframe(styled, use_container_width=True, hide_index=True)
    _panel_end()

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    _panel_start("Profit by Strategy")
    colors = [
        "#34d399" if value >= 0 else "#f87171"
        for value in strategy_df["Total Profit"]
    ]
    fig_strategy = go.Figure(
        go.Bar(
            x=strategy_df["Strategy"],
            y=strategy_df["Total Profit"],
            marker_color=colors,
            hovertemplate="<b>%{x}</b><br>Profit: $%{y:,.2f}<extra></extra>",
        )
    )
    _bar_layout(fig_strategy, height=260)
    st.plotly_chart(fig_strategy, use_container_width=True, config={"displayModeBar": False})
    _panel_end()


def render_analytics() -> None:
    _render_page_header()

    analytics = get_analytics()

    if analytics is None:
        st.info(
            "Not enough historical data yet. "
            "The system needs at least 2 daily snapshots to calculate analytics."
        )
        return

    df = analytics["dataframe"]
    strategy_df = analytics["strategy_performance"]

    tab_overview, tab_risk, tab_benchmark, tab_strategy = st.tabs([
        "Overview",
        "Risk",
        "Benchmark",
        "Strategy",
    ])

    with tab_overview:
        _render_overview_tab(analytics, df)

    with tab_risk:
        _render_risk_tab(analytics, df)

    with tab_benchmark:
        _render_benchmark_tab(df)

    with tab_strategy:
        _render_strategy_tab(strategy_df)
