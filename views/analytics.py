import plotly.express as px
import streamlit as st

from database.database import get_setting
from services.analytics_service import get_analytics
from services.benchmark_service import (
    BENCHMARKS,
    get_benchmark_comparison,
)


def render_analytics():

    st.markdown("## 📈 Advanced Analytics")

    analytics = get_analytics()

    if analytics is None:
        st.info(
            "Not enough historical data yet. "
            "The system needs at least 2 daily snapshots to calculate analytics."
        )
        return

    df = analytics["dataframe"]

    # =====================================================
    # RISK SUMMARY
    # =====================================================

    st.markdown("### Risk & Return Summary")

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "Cumulative Return",
        f"{analytics['cumulative_return']:+.2f}%",
    )

    c2.metric(
        "Ann. Volatility",
        f"{analytics['annualized_volatility']:.2f}%",
    )

    c3.metric(
        "Ann. Sharpe",
        f"{analytics['annualized_sharpe']:.2f}",
    )

    c4.metric(
        "Max Drawdown",
        f"{analytics['max_drawdown']:+.2f}%",
    )

    c5, c6, c7, c8 = st.columns(4)

    c5.metric(
        "Sortino Ratio",
        f"{analytics['sortino_ratio']:.2f}",
    )

    c6.metric(
        "Win Rate",
        f"{analytics['win_rate']:.2f}%",
    )

    c7.metric(
        "Best Day",
        f"{analytics['best_day']:+.2f}%",
    )

    c8.metric(
        "Worst Day",
        f"{analytics['worst_day']:+.2f}%",
    )

    st.divider()

    # =====================================================
    # PORTFOLIO VALUE
    # =====================================================

    st.markdown("### Portfolio Value Over Time")

    fig_value = px.line(
        df,
        x="snapshot_date",
        y="portfolio_value",
        markers=True,
        title="Portfolio Value History",
    )

    fig_value.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=420,
    )

    st.plotly_chart(
        fig_value,
        use_container_width=True,
    )

    # =====================================================
    # RETURNS GRID
    # =====================================================

    left, right = st.columns(2)

    with left:

        st.markdown("### Cumulative Return")

        fig_return = px.line(
            df,
            x="snapshot_date",
            y="cumulative_return",
            markers=True,
            title="Cumulative Return Over Time",
        )

        fig_return.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            height=380,
        )

        st.plotly_chart(
            fig_return,
            use_container_width=True,
        )

    with right:

        st.markdown("### Rolling 7D Return")

        fig_rolling_return = px.line(
            df,
            x="snapshot_date",
            y="rolling_return_7d",
            markers=True,
            title="Rolling 7-Day Return",
        )

        fig_rolling_return.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            height=380,
        )

        st.plotly_chart(
            fig_rolling_return,
            use_container_width=True,
        )

    # =====================================================
    # DAILY RETURN + VOLATILITY
    # =====================================================

    left2, right2 = st.columns(2)

    with left2:

        st.markdown("### Daily Returns")

        fig_daily = px.bar(
            df,
            x="snapshot_date",
            y="daily_return",
            title="Daily Portfolio Returns",
        )

        fig_daily.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            height=380,
        )

        st.plotly_chart(
            fig_daily,
            use_container_width=True,
        )

    with right2:

        st.markdown("### Rolling Volatility")

        volatility_plot_df = df[
            [
                "snapshot_date",
                "rolling_volatility_7d",
                "rolling_volatility_30d",
            ]
        ].melt(
            id_vars="snapshot_date",
            var_name="Metric",
            value_name="Volatility",
        )

        fig_vol = px.line(
            volatility_plot_df,
            x="snapshot_date",
            y="Volatility",
            color="Metric",
            markers=True,
            title="Rolling Volatility",
        )

        fig_vol.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            height=380,
        )

        st.plotly_chart(
            fig_vol,
            use_container_width=True,
        )

    # =====================================================
    # DRAWDOWN
    # =====================================================

    st.markdown("### Drawdown")

    fig_drawdown = px.area(
        df,
        x="snapshot_date",
        y="drawdown",
        title="Portfolio Drawdown",
    )

    fig_drawdown.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=420,
    )

    st.plotly_chart(
        fig_drawdown,
        use_container_width=True,
    )

    st.divider()

    # =====================================================
    # STRATEGY PERFORMANCE
    # =====================================================

    st.markdown("## 🎯 Performance by Strategy")

    strategy_df = analytics["strategy_performance"]

    if strategy_df.empty:
        st.info("No strategy performance data yet.")
    else:

        st.dataframe(
            strategy_df.style.format({
                "Portfolio Value": "${:,.2f}",
                "Cash": "${:,.2f}",
                "Holdings Value": "${:,.2f}",
                "Total Profit": "${:,.2f}",
                "Fees": "${:,.2f}",
                "Allocation %": "{:.2f}%",
            }),
            use_container_width=True,
            hide_index=True,
        )

        fig_strategy = px.bar(
            strategy_df,
            x="Strategy",
            y="Total Profit",
            title="Total Profit by Strategy",
        )

        fig_strategy.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            height=420,
        )

        st.plotly_chart(
            fig_strategy,
            use_container_width=True,
        )

    st.divider()

    # =====================================================
    # BENCHMARK COMPARISON
    # =====================================================

    st.markdown("## 🧭 Benchmark Comparison")

    default_benchmark = get_setting(
        "default_benchmark",
        "S&P 500",
    )

    benchmark_names = list(BENCHMARKS.keys())

    selected_benchmark = st.selectbox(
        "Choose benchmark",
        benchmark_names,
        index=benchmark_names.index(default_benchmark)
        if default_benchmark in benchmark_names
        else 0,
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

    b1, b2, b3 = st.columns(3)

    b1.metric(
        "Portfolio Return",
        f"{latest_portfolio_return:+.2f}%",
    )

    b2.metric(
        f"{selected_benchmark} Return",
        f"{latest_benchmark_return:+.2f}%",
    )

    b3.metric(
        "Relative Performance",
        f"{relative_performance:+.2f}%",
    )

    benchmark_plot_df = benchmark_df[
        [
            "snapshot_date",
            "portfolio_return",
            "benchmark_return",
        ]
    ].rename(
        columns={
            "portfolio_return": "Portfolio",
            "benchmark_return": selected_benchmark,
        }
    )

    benchmark_plot_df = benchmark_plot_df.melt(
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
        title=f"Portfolio vs {selected_benchmark}",
    )

    fig_benchmark.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=450,
    )

    st.plotly_chart(
        fig_benchmark,
        use_container_width=True,
    )