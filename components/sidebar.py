import streamlit as st
from datetime import date
from textwrap import dedent

from database.database import (
    insert_transaction,
    delete_transaction,
)


_NAV_ITEMS = [
    ("Dashboard", "◉"),
    ("Portfolio", "◫"),
    ("Analytics", "◇"),
    ("Watchlist", "◎"),
    ("Transactions", "⇄"),
    ("Import", "⊕"),
    ("Export", "↗"),
]


def sidebar_html(html: str):
    st.sidebar.markdown(
        dedent(html).strip(),
        unsafe_allow_html=True,
    )


def render_sidebar():

    if "active_page" not in st.session_state:
        st.session_state.active_page = "Dashboard"

    # BRAND
    sidebar_html("""
    <div class="sb-brand">
        <div class="sb-brand-mark">◈</div>
        <div>
            <div class="sb-brand-name">Apex Capital</div>
            <div class="sb-brand-tag">Portfolio OS</div>
        </div>
    </div>
    """)

    # NAVIGATION
    sidebar_html('<p class="sb-micro-label">Navigate</p>')

    for page_name, icon in _NAV_ITEMS:
        is_active = st.session_state.active_page == page_name

        clicked = st.sidebar.button(
            f"{icon} {page_name}",
            key=f"nav__{page_name}",
            use_container_width=True,
            type="primary" if is_active else "secondary",
        )

        if clicked:
            st.session_state.active_page = page_name
            st.rerun()

    sidebar_html('<div class="sb-hairline"></div>')

    # PORTFOLIO QUICK STATS
    try:
        from services.portfolio_service import get_portfolio_data

        portfolio = get_portfolio_data()

        aum = portfolio.get("portfolio_value", 0)
        cash = portfolio.get("cash", 0)
        pnl = portfolio.get("total_profit", 0)

        pnl_sign = "+" if pnl >= 0 else ""
        pnl_color = "#34d399" if pnl >= 0 else "#f87171"

        sidebar_html(f"""
        <div class="sb-stats-card">
            <div class="sb-stats-row sb-stats-row--main">
                <div>
                    <div class="sb-stats-label">TOTAL AUM</div>
                    <div class="sb-stats-value">${aum:,.0f}</div>
                </div>
                <div style="text-align:right">
                    <div class="sb-stats-label">P&amp;L</div>
                    <div class="sb-stats-value" style="color:{pnl_color}">
                        {pnl_sign}${abs(pnl):,.0f}
                    </div>
                </div>
            </div>
            <div class="sb-stats-row sb-stats-sub">
                <span class="sb-stats-sublabel">Cash</span>
                <span class="sb-stats-subvalue">${cash:,.0f}</span>
            </div>
        </div>
        """)

    except Exception:
        pass

    sidebar_html('<div class="sb-hairline"></div>')

    # TRANSACTION FORM
    with st.sidebar.expander("＋ New Transaction", expanded=False):

        transaction_type = st.selectbox(
            "Type",
            ["DEPOSIT", "BUY", "SELL"],
        )

        if transaction_type == "DEPOSIT":
            strategy = "Cash"
            asset_class = "Cash"
        else:
            strategy = st.selectbox(
                "Strategy",
                ["Long-Term", "Swing Trade"],
            )

            asset_class = st.selectbox(
                "Asset Class",
                ["Stock", "ETF", "Crypto ETF", "Bond", "Commodity"],
            )

        currency = st.selectbox(
            "Currency",
            ["USD", "ILS"],
        )

        transaction_date = st.date_input(
            "Date",
            value=date.today(),
        )

        if transaction_type == "DEPOSIT":
            original_amount = st.number_input(
                "Amount",
                min_value=0.0,
                step=100.0,
            )

            ticker = ""
            shares = 0.0
            price = 0.0

        else:
            ticker = st.text_input("Ticker").strip().upper()

            shares = st.number_input(
                "Shares",
                min_value=0.0,
                step=1.0,
            )

            price = st.number_input(
                f"Price ({currency})",
                min_value=0.0,
                step=1.0,
            )

            original_amount = shares * price

            label = (
                "Estimated Cost"
                if transaction_type == "BUY"
                else "Estimated Proceeds"
            )

            st.caption(
                f"{label}: {original_amount:,.2f} {currency}"
            )

        with st.expander("Fees", expanded=False):

            fee_amount = st.number_input(
                "Fee Amount",
                min_value=0.0,
                step=1.0,
            )

            fee_currency = st.selectbox(
                "Fee Currency",
                ["USD", "ILS"],
                index=0 if currency == "USD" else 1,
            )

        if st.button(
            "Confirm Transaction",
            use_container_width=True,
            type="primary",
        ):

            if transaction_type == "DEPOSIT" and original_amount <= 0:
                st.error("Deposit amount must be greater than 0.")
                return st.session_state.active_page

            if transaction_type in ("BUY", "SELL"):
                if not ticker:
                    st.error("Ticker is required.")
                    return st.session_state.active_page

                if shares <= 0:
                    st.error("Shares must be greater than 0.")
                    return st.session_state.active_page

                if price <= 0:
                    st.error("Price must be greater than 0.")
                    return st.session_state.active_page

            try:
                insert_transaction(
                    transaction_type=transaction_type,
                    ticker=ticker,
                    shares=shares,
                    price=price,
                    currency=currency,
                    original_amount=original_amount,
                    fee_amount=fee_amount,
                    fee_currency=fee_currency,
                    date=transaction_date,
                    strategy=strategy,
                    asset_class=asset_class,
                )

                st.success("Transaction added.")
                st.rerun()

            except ValueError as exc:
                st.error(str(exc))

    # DELETE
    with st.sidebar.expander("🗑 Remove Transaction", expanded=False):

        transaction_id = st.number_input(
            "Transaction ID",
            min_value=1,
            step=1,
        )

        if st.button(
            "Delete Transaction",
            use_container_width=True,
        ):
            delete_transaction(transaction_id)
            st.rerun()

    return st.session_state.active_page