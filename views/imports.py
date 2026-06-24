import json

import pandas as pd
import streamlit as st

from components.cards import insight_card
from services.import_service import (
    SUPPORTED_BROKERS,
    build_reconciliation_summary,
    parse_broker_statements,
)


_PREVIEW_COLUMNS = [
    "date",
    "source_file",
    "security_id",
    "security_name",
    "raw_action",
    "normalized_type",
    "quantity",
    "execution_price",
    "amount",
    "fee",
    "tax",
    "cash_delta",
    "holdings_delta",
    "cash_balance_after",
    "confidence",
    "notes",
]

_DEBUG_COLUMNS = [
    "source_file",
    "date",
    "raw_action",
    "normalized_type",
    "classification_reason",
    "regex_matches",
    "source_line",
]

_TYPE_COLORS = {
    "BUY": "color: #34d399; font-weight: 600",
    "SELL": "color: #f87171; font-weight: 600",
    "DEPOSIT": "color: #38bdf8; font-weight: 600",
    "WITHDRAWAL": "color: #f87171; font-weight: 600",
    "FEE": "color: #fbbf24; font-weight: 600",
    "TAX": "color: #fbbf24; font-weight: 600",
    "INTEREST": "color: #a78bfa; font-weight: 600",
    "FX_CONVERSION": "color: #a78bfa; font-weight: 600",
    "BENEFIT": "color: #34d399; font-weight: 600",
    "CASH_ADJUSTMENT": "color: #7d92a8; font-weight: 600",
    "UNKNOWN": "color: #f87171; font-weight: 700",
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
                <div class="page-title">Import</div>
                <div class="page-subtitle">Broker reconciliation · Excellence / Xnes multi-statement preview</div>
            </div>
            <div class="page-badge">
                <span class="status-dot"></span>&nbsp;Preview Only
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _format_money(value) -> str:
    if pd.isna(value) or value is None:
        return "—"
    return f"₪{value:,.2f}"


def _style_preview_df(df: pd.DataFrame):
    def color_type(val):
        if isinstance(val, str):
            return _TYPE_COLORS.get(val, "")
        return ""

    def color_confidence(val):
        if val == "low":
            return "color: #f87171; font-weight: 600"
        if val == "medium":
            return "color: #fbbf24"
        return "color: #34d399"

    def highlight_unknown(row):
        if row.get("normalized_type") == "UNKNOWN":
            return ["background-color: rgba(248,113,113,0.12)"] * len(row)
        return [""] * len(row)

    formatters = {
        "quantity": lambda v: "—" if pd.isna(v) or v is None else f"{v:g}",
        "execution_price": _format_money,
        "amount": _format_money,
        "fee": _format_money,
        "tax": _format_money,
        "cash_delta": _format_money,
        "cash_balance_after": _format_money,
    }

    return (
        df.style
        .format(formatters)
        .map(color_type, subset=["normalized_type"])
        .map(color_confidence, subset=["confidence"])
        .apply(highlight_unknown, axis=1)
    )


def _render_summary_strip(summary: dict, files_processed: int) -> None:
    metrics = [
        ("Files", files_processed),
        ("Transactions", summary.get("total_rows", 0)),
        ("BUY", summary.get("buy_count", 0)),
        ("SELL", summary.get("sell_count", 0)),
        ("DEPOSIT", summary.get("deposit_count", 0)),
        ("FEE", summary.get("fee_count", 0)),
        ("TAX", summary.get("tax_count", 0)),
        ("FX", summary.get("fx_conversion_count", 0)),
        ("UNKNOWN", summary.get("unknown_count", 0)),
    ]
    cols = st.columns(len(metrics), gap="small")
    for col, (label, value) in zip(cols, metrics):
        with col:
            col.metric(label, value)


def _render_file_results(files: list[dict]) -> None:
    if not files:
        return

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    _panel_start("Files Processed", meta=f"{len(files)} statements")
    df_files = pd.DataFrame(files)
    st.dataframe(
        df_files,
        use_container_width=True,
        hide_index=True,
        height=min(260, 38 + len(df_files) * 35),
    )
    _panel_end()


def _render_debug(result: dict, rows: list[dict]) -> None:
    debug = result.get("debug", {})
    files_debug = debug.get("files", {})

    with st.expander("Parser debug"):
        if rows:
            debug_df = pd.DataFrame(rows)
            debug_cols = [c for c in _DEBUG_COLUMNS if c in debug_df.columns]
            if debug_cols:
                debug_display = debug_df[debug_cols].copy()
                if "regex_matches" in debug_display.columns:
                    debug_display["regex_matches"] = debug_display["regex_matches"].apply(
                        lambda value: json.dumps(value, ensure_ascii=False)
                        if isinstance(value, dict)
                        else value
                    )
                st.markdown("Classification detail")
                st.dataframe(
                    debug_display,
                    use_container_width=True,
                    hide_index=True,
                    height=min(420, 38 + len(debug_display) * 35),
                )

        for source_file, payload in files_debug.items():
            st.markdown(f"**{source_file}**")

            lines = payload.get("detected_transaction_lines", [])
            st.caption(f"Detected transaction lines: {len(lines)}")
            st.text("\n".join(lines[:120]) if lines else "No transaction-like lines detected.")

            raw_text = payload.get("raw_extracted_text", "")
            st.caption("Raw extracted text")
            st.text(raw_text or "No extracted text preview available.")


def render_imports() -> None:
    _render_page_header()

    insight_card(
        "Preview only",
        "No transactions are imported into the portfolio. This page parses broker PDFs "
        "and shows the reconciliation impact for review.",
        "warning",
    )

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    broker = st.selectbox("Broker", list(SUPPORTED_BROKERS.keys()))
    uploaded_files = st.file_uploader(
        "Upload monthly statements (PDF)",
        type=["pdf"],
        accept_multiple_files=True,
        help="Select one or more Excellence / Xnes monthly statement PDFs.",
    )

    if not uploaded_files:
        st.markdown('<div class="section-title">How it works</div>', unsafe_allow_html=True)
        st.markdown(
            """
            1. Select one or more monthly Excellence / Xnes PDF statements.  
            2. The parser searches for transaction sections and falls back to date-first rows.  
            3. Review normalized types, confidence, holdings impact, and cash impact.  
            4. UNKNOWN rows stay visible and must be reviewed before any future import path.
            """
        )
        return

    files_payload = [
        {
            "name": uploaded.name,
            "bytes": uploaded.read(),
        }
        for uploaded in uploaded_files
    ]

    with st.spinner("Parsing broker statements..."):
        result = parse_broker_statements(files_payload, broker=broker)

    for warning in result.get("warnings", []):
        st.warning(warning)

    if not result.get("success"):
        st.error(result.get("error") or "Failed to parse statements.")
        _render_debug(result, result.get("rows", []))
        return

    rows = result.get("rows", [])
    summary = result.get("summary", {})
    files = result.get("files", [])

    st.markdown('<div class="section-title">Import Summary</div>', unsafe_allow_html=True)
    _render_summary_strip(summary, files_processed=len(files))
    _render_file_results(files)

    if not rows:
        st.info("No transaction rows detected in the uploaded PDFs.")
        _render_debug(result, rows)
        return

    recon = build_reconciliation_summary(rows)
    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)

    r1, r2, r3, r4 = st.columns(4, gap="small")
    r1.metric("Trade Rows", recon["trade_rows"])
    r2.metric("Est. Cash Delta", f"₪{recon['estimated_cash_delta']:,.2f}")
    r3.metric("Est. Fees", f"₪{recon['estimated_fees']:,.2f}")
    r4.metric("Est. Taxes", f"₪{recon['estimated_taxes']:,.2f}")

    if recon["requires_review"]:
        insight_card(
            "Manual review required",
            f"{recon['unknown_rows']} row(s) are UNKNOWN. They remain visible below "
            "and should be resolved before enabling any database import.",
            "danger",
        )

    df = pd.DataFrame(rows)
    display_cols = [c for c in _PREVIEW_COLUMNS if c in df.columns]
    display_df = df[display_cols].copy()

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    _panel_start("Parsed Statement Preview", meta=f"{len(display_df)} rows across {len(files)} files")
    st.dataframe(
        _style_preview_df(display_df),
        use_container_width=True,
        hide_index=True,
        height=min(560, 38 + len(display_df) * 35),
    )
    _panel_end()

    unknown_df = df[df["normalized_type"] == "UNKNOWN"] if "normalized_type" in df.columns else pd.DataFrame()
    if not unknown_df.empty:
        st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
        _panel_start("Unknown Rows", meta=f"{len(unknown_df)} need review")
        review_cols = [
            "date",
            "source_file",
            "raw_action",
            "normalized_type",
            "amount",
            "classification_reason",
            "notes",
            "source_line",
        ]
        review_cols = [c for c in review_cols if c in unknown_df.columns]
        st.dataframe(
            unknown_df[review_cols],
            use_container_width=True,
            hide_index=True,
            height=min(360, 38 + len(unknown_df) * 35),
        )
        _panel_end()

    with st.expander("Impact legend"):
        st.markdown(
            """
            | Type | Holdings | Cash ledger |
            |------|----------|-------------|
            | BUY / SELL | Affects position quantity | Trade proceeds + costs |
            | DEPOSIT / WITHDRAWAL | — | Cash in / out |
            | FEE / TAX / INTEREST | — | Cash adjustment |
            | FX_CONVERSION | — | Currency conversion |
            | BENEFIT / CASH_ADJUSTMENT | — | Cash adjustment |
            | UNKNOWN | Review manually | Review manually |
            """
        )

    _render_debug(result, rows)
