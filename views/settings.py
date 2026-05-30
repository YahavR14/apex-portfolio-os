import streamlit as st

from database.database import (
    get_setting,
    set_setting,
)


def render_settings():

    st.markdown("## ⚙️ Settings")

    st.caption(
        "Configure default preferences for portfolio tracking, fees, "
        "currency, and benchmark behavior."
    )

    st.divider()

    currencies = ["USD", "ILS"]

    current_base_currency = get_setting("base_currency", "USD")

    base_currency = st.selectbox(
        "Base Currency",
        currencies,
        index=currencies.index(current_base_currency)
        if current_base_currency in currencies
        else 0,
    )

    strategies = [
        "Long-Term",
        "Swing Trade",
        "Crypto",
        "Cash",
    ]

    current_strategy = get_setting("default_strategy", "Long-Term")

    default_strategy = st.selectbox(
        "Default Strategy",
        strategies,
        index=strategies.index(current_strategy)
        if current_strategy in strategies
        else 0,
    )

    benchmarks = [
        "S&P 500",
        "Nasdaq 100",
        "Dow Jones",
        "Gold",
        "Bitcoin",
    ]

    current_benchmark = get_setting("default_benchmark", "S&P 500")

    default_benchmark = st.selectbox(
        "Default Benchmark",
        benchmarks,
        index=benchmarks.index(current_benchmark)
        if current_benchmark in benchmarks
        else 0,
    )

    default_trade_fee = st.number_input(
        "Default Trade Fee",
        min_value=0.0,
        value=float(get_setting("default_trade_fee", "0")),
        step=1.0,
    )

    default_fx_fee = st.number_input(
        "Default FX Fee / Spread",
        min_value=0.0,
        value=float(get_setting("default_fx_fee", "0")),
        step=0.01,
    )

    st.divider()

    if st.button("Save Settings", use_container_width=True):

        set_setting("base_currency", base_currency)
        set_setting("default_strategy", default_strategy)
        set_setting("default_benchmark", default_benchmark)
        set_setting("default_trade_fee", str(default_trade_fee))
        set_setting("default_fx_fee", str(default_fx_fee))

        st.success("Settings saved successfully.")
        st.rerun()