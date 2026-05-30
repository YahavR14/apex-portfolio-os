import pandas as pd
import streamlit as st

from database.database import fetch_transactions


_LEDGER_COLUMNS = [
    "ID",
    "Date",
    "Type",
    "Ticker",
    "Strategy",
    "Asset Class",
    "Shares",
    "Price",
    "Currency",
    "USD Amount",
    "Fee",
]

_TYPE_COLORS = {
    "BUY": "color: #34d399; font-weight: 600",
    "SELL": "color: #f87171; font-weight: 600",
    "DEPOSIT": "color: #38bdf8; font-weight: 600",
}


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


def _render_page_header() -> None:
    st.markdown(
        """
        <div class="page-header">
            <div>
                <div class="page-title">Transactions</div>
                <div class="page-subtitle">Financial ledger · trade history · cash flows</div>
            </div>
            <div class="page-badge">
                <span class="status-dot"></span>&nbsp;Ledger
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _build_ledger_df(transactions: list) -> pd.DataFrame:
    rows = []
    for tx in transactions:
        rows.append({
            "ID": tx[0],
            "Date": tx[13],
            "Type": tx[1],
            "Ticker": tx[2] or "—",
            "Strategy": tx[14] if len(tx) > 14 and tx[14] else "Unassigned",
            "Asset Class": tx[15] if len(tx) > 15 and tx[15] else "Unassigned",
            "Shares": tx[3],
            "Price": tx[4],
            "Currency": tx[5] or "—",
            "USD Amount": tx[8],
            "Fee": tx[11] if len(tx) > 11 else 0.0,
        })
    df = pd.DataFrame(rows)
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    return df.sort_values(["Date", "ID"], ascending=[False, False]).reset_index(drop=True)


def _apply_filters(
    df: pd.DataFrame,
    type_filter: str,
    strategy_filter: str,
    asset_filter: str,
    ticker_search: str,
) -> pd.DataFrame:
    filtered = df.copy()
    if type_filter != "All":
        filtered = filtered[filtered["Type"] == type_filter]
    if strategy_filter != "All":
        filtered = filtered[filtered["Strategy"] == strategy_filter]
    if asset_filter != "All":
        filtered = filtered[filtered["Asset Class"] == asset_filter]
    if ticker_search.strip():
        query = ticker_search.strip().upper()
        filtered = filtered[
            filtered["Ticker"].astype(str).str.upper().str.contains(query, na=False)
        ]
    return filtered


def _is_blank(value) -> bool:
    return value is None or (isinstance(value, float) and pd.isna(value))


def _fmt_shares(value) -> str:
    return "—" if _is_blank(value) else f"{value:,.4f}"


def _fmt_price(value) -> str:
    return "—" if _is_blank(value) else f"${value:,.2f}"


def _fmt_currency(value) -> str:
    return "—" if _is_blank(value) else f"${value:,.2f}"


def _fmt_date(value) -> str:
    return value.strftime("%Y-%m-%d") if pd.notna(value) else "—"


def _style_ledger_df(df: pd.DataFrame):
    def color_type(val):
        if isinstance(val, str):
            return _TYPE_COLORS.get(val.upper(), "")
        return ""

    return (
        df.style
        .format({
            "Shares": _fmt_shares,
            "Price": _fmt_price,
            "USD Amount": _fmt_currency,
            "Fee": _fmt_currency,
            "Date": _fmt_date,
        })
        .map(color_type, subset=["Type"])
    )


def render_transactions() -> None:
    _render_page_header()

    transactions = fetch_transactions()
    if not transactions:
        st.info("No transactions yet.")
        return

    df = _build_ledger_df(transactions)

    st.markdown('<div class="section-title">Filters</div>', unsafe_allow_html=True)
    f1, f2, f3, f4 = st.columns(4, gap="small")
    with f1:
        type_filter = st.selectbox(
            "Type",
            ["All"] + sorted(df["Type"].dropna().unique().tolist()),
        )
    with f2:
        strategy_filter = st.selectbox(
            "Strategy",
            ["All"] + sorted(df["Strategy"].dropna().unique().tolist()),
        )
    with f3:
        asset_filter = st.selectbox(
            "Asset Class",
            ["All"] + sorted(df["Asset Class"].dropna().unique().tolist()),
        )
    with f4:
        ticker_search = st.text_input(
            "Ticker",
            placeholder="Search ticker…",
        )

    filtered_df = _apply_filters(df, type_filter, strategy_filter, asset_filter, ticker_search)
    display_df = filtered_df[_LEDGER_COLUMNS].copy()

    if display_df.empty:
        st.info("No transactions match the current filters.")
        return

    buys = (display_df["Type"] == "BUY").sum()
    sells = (display_df["Type"] == "SELL").sum()
    deposits = (display_df["Type"] == "DEPOSIT").sum()

    s1, s2, s3, s4 = st.columns(4, gap="small")
    s1.metric("Entries", len(display_df))
    s2.metric("Buys", buys)
    s3.metric("Sells", sells)
    s4.metric("Deposits", deposits)

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    meta = f"{len(display_df)} entries · newest first"
    _panel_start("Transaction Ledger", meta=meta)
    st.dataframe(
        _style_ledger_df(display_df),
        use_container_width=True,
        hide_index=True,
        height=min(480, 38 + len(display_df) * 35),
    )
    _panel_end()
