import json

import pandas as pd
import streamlit as st

from components.cards import insight_card
from services.import_service import (
    SUPPORTED_BROKERS,
    build_import_qa_report_rows,
    build_reconciliation_summary,
    display_security_name,
    fetch_import_history,
    filter_import_preview_rows,
    human_broker_text,
    normalize_hebrew_display,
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
    "duplicate_status",
    "fingerprint",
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
    "POSITION_TRANSFER_IN": "color: #38bdf8; font-weight: 700",
    "POSITION_TRANSFER_OUT": "color: #38bdf8; font-weight: 700",
    "CASH_TRANSFER_IN": "color: #34d399; font-weight: 700",
    "CASH_TRANSFER_OUT": "color: #f87171; font-weight: 700",
    "UNKNOWN": "color: #f87171; font-weight: 700",
}


_WIZARD_STEPS = [
    "1. Upload",
    "2. Preview",
    "3. Audit & Reconciliation",
    "4. Ready to Import",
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


def _render_waiting_state(step_name: str) -> None:
    st.info(f"Upload broker statements in Step 1 to continue to {step_name}.")


def _format_money(value) -> str:
    if pd.isna(value) or value is None:
        return "—"
    return f"₪{value:,.2f}"


def _normalize_display_df(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df

    display_df = df.copy()
    if "security_name" in display_df.columns:
        display_df["security_name"] = display_df.apply(
            lambda row: display_security_name(row.to_dict()),
            axis=1,
        )
    if "raw_action" in display_df.columns and "normalized_type" in display_df.columns:
        display_df["raw_action"] = display_df.apply(
            lambda row: human_broker_text(row.to_dict()),
            axis=1,
        )

    text_columns = [
        "raw_action",
        "action_type_raw",
        "notes",
        "audit_notes",
        "classification_reason",
        "source_line",
        "original_broker_text",
        "original_broker_text_readable",
        "readable_interpretation",
        "explanation",
        "rule",
    ]
    for col in text_columns:
        if col in display_df.columns:
            display_df[col] = display_df[col].apply(normalize_hebrew_display)
    return display_df


def _style_preview_df(df: pd.DataFrame):
    def color_type(val):
        if isinstance(val, str):
            return _TYPE_COLORS.get(val, "")
        return ""

    def color_confidence(val):
        text = str(val).lower()
        if "low" in text:
            return "color: #f87171; font-weight: 600"
        if "medium" in text:
            return "color: #fbbf24; font-weight: 600"
        if "high" in text:
            return "color: #34d399; font-weight: 600"
        return ""

    def color_duplicate_status(val):
        if val == "Duplicate in batch":
            return "color: #fbbf24; font-weight: 700"
        if val == "Already Imported":
            return "color: #f87171; font-weight: 700"
        if val == "New":
            return "color: #34d399; font-weight: 600"
        return ""

    def highlight_review(row):
        confidence = str(row.get("confidence", "")).lower()
        duplicate_status = row.get("duplicate_status")
        if duplicate_status and duplicate_status != "New":
            return ["background-color: rgba(251,191,36,0.14)"] * len(row)
        needs_review = (
            row.get("normalized_type") == "UNKNOWN"
            or "low" in confidence
            or "medium" in confidence
        )
        if needs_review:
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
        .map(color_duplicate_status, subset=["duplicate_status"])
        .apply(highlight_review, axis=1)
    )


def _render_summary_strip(summary: dict, files_processed: int) -> None:
    metrics = [
        ("Files", files_processed),
        ("Transactions", summary.get("total_rows", 0)),
        ("New", summary.get("new_rows", 0)),
        ("Duplicates", summary.get("duplicate_rows", 0)),
        ("BUY", summary.get("buy_count", 0)),
        ("SELL", summary.get("sell_count", 0)),
        ("DEPOSIT", summary.get("deposit_count", 0)),
        ("Position Xfer", summary.get("position_transfer_count", 0)),
        ("Cash Xfer", summary.get("cash_transfer_count", 0)),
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


def _render_import_history() -> None:
    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown('<div class="section-title">Import History</div>', unsafe_allow_html=True)

    try:
        history = fetch_import_history()
    except Exception as exc:
        st.warning(f"Import history is not available yet: {exc}")
        return

    if not history:
        st.caption("No broker import batches have been recorded yet.")
        return

    history_df = pd.DataFrame(history)
    display_cols = [
        "ID",
        "Broker",
        "Account",
        "Created",
        "Status",
        "Rows",
        "Imported",
        "Duplicates",
        "Manual Review",
        "Confidence",
    ]
    display_cols = [col for col in display_cols if col in history_df.columns]
    st.dataframe(
        history_df[display_cols],
        use_container_width=True,
        hide_index=True,
        height=min(320, 38 + len(history_df) * 35),
    )


def _render_duplicate_rows_panel(summary: dict, show_all_rows: bool) -> None:
    duplicate_rows = summary.get("duplicate_rows", 0)
    if not duplicate_rows:
        return

    hidden_rows = 0 if show_all_rows else summary.get("hidden_duplicate_rows", 0)

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown('<div class="section-title">Duplicate Rows</div>', unsafe_allow_html=True)
    d1, d2, d3 = st.columns(3, gap="small")
    d1.metric("Duplicate Rows", duplicate_rows)
    d2.metric("Hidden in Preview", hidden_rows)
    d3.metric("Display Mode", "All rows" if show_all_rows else "Importable only")
    st.caption(
        "Duplicate rows are still kept in the parsed batch with their fingerprint and status. "
        "The default preview hides repeated batch rows so parser overlap does not crowd the import review."
    )


def _render_qa_report_download(result: dict) -> None:
    qa_rows = build_import_qa_report_rows(result)
    if not qa_rows:
        return

    qa_df = pd.DataFrame(qa_rows)
    csv_bytes = qa_df.to_csv(index=False).encode("utf-8-sig")
    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.download_button(
        "Download Import QA Report CSV",
        data=csv_bytes,
        file_name="import_qa_report.csv",
        mime="text/csv",
        use_container_width=True,
    )


def _render_executive_import_summary(
    broker: str,
    summary: dict,
    analysis: dict,
    files: list[dict],
) -> None:
    executive = analysis.get("executive_summary", {}) if analysis else {}
    readiness = analysis.get("readiness_scores", {}) if analysis else {}
    st.markdown('<div class="section-title">Executive Import Summary</div>', unsafe_allow_html=True)

    metrics = [
        ("Broker", broker),
        ("Statements analysed", executive.get("statements_detected", len(files))),
        ("Period", executive.get("statement_date_range", "—")),
        ("Transactions", summary.get("total_rows", executive.get("total_broker_transactions_detected", 0))),
        ("Buys", summary.get("buy_count", 0)),
        ("Sells", summary.get("sell_count", 0)),
        ("Transfers", summary.get("position_transfer_count", 0)),
        ("Deposits", summary.get("deposit_count", 0) + summary.get("cash_transfer_in_count", 0)),
        ("Taxes", summary.get("tax_count", 0)),
        ("Fees", summary.get("fee_count", 0)),
        ("Interest", summary.get("interest_count", 0)),
        ("FX Conversions", summary.get("fx_conversion_count", 0)),
        ("UNKNOWN", summary.get("unknown_count", 0)),
        ("Manual Review", summary.get("manual_review_rows", executive.get("manual_review", 0))),
        ("Parser Confidence", f"{executive.get('parser_confidence', 0):.0f}%"),
        ("Import Readiness", f"{readiness.get('overall_import_readiness', summary.get('readiness_score', 0)):.0f}%"),
    ]

    for start in range(0, len(metrics), 4):
        cols = st.columns(4, gap="small")
        for col, (label, value) in zip(cols, metrics[start:start + 4]):
            col.metric(label, value)

    if summary.get("position_transfer_count", 0):
        st.info("Portfolio migration detected. Transferred positions will require cost-basis confirmation before import.")


def _render_reconciliation_summary(reconciliation: dict) -> None:
    if not reconciliation:
        return

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown('<div class="section-title">Reconciliation Summary</div>', unsafe_allow_html=True)

    summary_rows = reconciliation.get("summary_rows", [])
    score = reconciliation.get("confidence_score", 0)
    ending_cash = next(
        (row for row in summary_rows if row.get("Item") == "Ending cash balance"),
        {},
    )
    cash_difference = ending_cash.get("Difference")

    c1, c2, c3, c4, c5 = st.columns(5, gap="small")
    c1.metric("Broker Ending Cash", _format_money(ending_cash.get("Broker")))
    c2.metric("Calculated Ending Cash", _format_money(ending_cash.get("Calculated")))
    c3.metric("Difference", _format_money(cash_difference))
    c4.metric("Confidence", f"{score:.0f}%")
    c5.metric("Cash Movement", _format_money(reconciliation.get("cash_movements_total")))

    if summary_rows:
        df_recon = pd.DataFrame(summary_rows)
        display_df = df_recon.copy()
        for col in ["Broker", "Calculated", "Difference"]:
            if col in display_df.columns:
                display_df[col] = display_df[col].apply(_format_money)
        st.dataframe(
            display_df,
            use_container_width=True,
            hide_index=True,
            height=min(260, 38 + len(display_df) * 35),
        )

    notes = reconciliation.get("notes", [])
    if notes:
        st.markdown("**Reason for Difference / Confidence Notes**")
        for note in notes:
            st.caption(f"• {normalize_hebrew_display(note)}")


def _session_payload(result: dict) -> dict:
    return result.get("session") or {}


def _render_import_analysis(result: dict) -> None:
    session = _session_payload(result)
    analysis = session.get("analysis") or result.get("analysis", {})
    if not analysis:
        return

    executive = analysis.get("executive_summary", {})
    validation = analysis.get("validation", {})
    verdict = analysis.get("final_verdict", {})

    st.markdown('<div class="section-title">Import Analysis</div>', unsafe_allow_html=True)
    st.markdown("**Executive Summary**")

    metrics = [
        ("Files Uploaded", executive.get("files_uploaded", 0)),
        ("Statements Detected", executive.get("statements_detected", 0)),
        ("Date Range", executive.get("statement_date_range", "—")),
        ("Broker Transactions", executive.get("total_broker_transactions_detected", 0)),
        ("Classified", executive.get("successfully_classified", 0)),
        ("Manual Review", executive.get("manual_review", 0)),
        ("Unknown", executive.get("unknown", 0)),
        ("Duplicate Rows", executive.get("duplicate_rows", 0)),
        ("Parser Confidence", f"{executive.get('parser_confidence', 0):.0f}%"),
        ("Reconciliation", f"{executive.get('reconciliation_confidence', 0):.0f}%"),
    ]
    for chunk_start in range(0, len(metrics), 5):
        cols = st.columns(min(5, len(metrics) - chunk_start), gap="small")
        for col, (label, value) in zip(cols, metrics[chunk_start:chunk_start + 5]):
            col.metric(label, value)

    if executive.get("parser_confidence", 0) < 90:
        st.warning("Parser confidence is below 90%. Review the notes below before enabling any future import.")
        for reason in executive.get("confidence_reasons", []):
            st.caption(f"• {reason}")

    _render_qa_report_download(result)
    _render_portfolio_story(analysis.get("portfolio_story", {}))
    _render_readiness_scores(analysis.get("readiness_scores", {}))
    _render_import_risk_analysis(analysis.get("risk_analysis", []))
    _render_internal_consistency(analysis.get("internal_consistency", {}))
    _render_monthly_continuity(analysis.get("monthly_continuity", {}))
    _render_holdings_timeline(analysis.get("holdings_timeline", []))
    _render_broker_coverage(analysis.get("broker_coverage", {}))
    _render_database_field_checklist(analysis.get("database_field_checklist", []))
    _render_cost_basis_workflow(analysis.get("cost_basis_workflow", {}))
    _render_stress_test_summary(analysis.get("stress_test_summary", {}))
    _render_statement_timeline(analysis.get("statement_timeline", []))
    _render_transaction_breakdown(analysis.get("transaction_breakdown", {}))
    _render_transaction_explanations(analysis.get("transaction_explanations", []))
    _render_parser_decisions(analysis.get("parser_decisions", []))
    _render_validation_block(validation)
    _render_reconciliation_summary(analysis.get("reconciliation", {}))

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown("**Final Verdict**")
    status = verdict.get("simple_status") or verdict.get("status", "—")
    reason = verdict.get("simple_reason") or verdict.get("reason", "")
    message = f"{status} — {reason}" if reason else status
    if status == "READY":
        st.success(message)
    elif status == "NOT READY":
        st.error(message)
    else:
        st.warning(message)


def _render_portfolio_story(story: dict) -> None:
    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown("**Portfolio Story**")

    if not story:
        st.caption("No portfolio story is available yet.")
        return

    overall = story.get("overall", {})
    st.info(overall.get("headline", "Statements analyzed."))
    cols = st.columns(5, gap="small")
    cols[0].metric("Files Analyzed", overall.get("files_analyzed", 0))
    cols[1].metric("Transactions", overall.get("transactions_parsed", 0))
    cols[2].metric("Buys", overall.get("buys", 0))
    cols[3].metric("Sells", overall.get("sells", 0))
    cols[4].metric("Transfers", overall.get("transfers", 0))

    cols2 = st.columns(5, gap="small")
    cols2[0].metric("Deposits", overall.get("deposits", 0))
    cols2[1].metric("FX", overall.get("fx_conversions", 0))
    cols2[2].metric("Interest", overall.get("interest_payments", 0))
    cols2[3].metric("Fees", overall.get("fees", 0))
    cols2[4].metric("Taxes", overall.get("taxes", 0))

    for statement in story.get("statements", []):
        st.markdown(f"**{statement.get('label', statement.get('source_file', 'Statement'))}**")
        for item in statement.get("story", []):
            st.caption(f"• {normalize_hebrew_display(item)}")


def _render_statement_timeline(statements: list[dict]) -> None:
    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown("**Statement Timeline**")

    if not statements:
        st.caption("No statements were detected.")
        return

    for statement in statements:
        with st.container():
            st.markdown(f"**{statement.get('label', statement.get('source_file', 'Statement'))}**")
            st.caption(f"{statement.get('status', '—')} · {statement.get('source_file', '')}")

            c1, c2, c3, c4, c5 = st.columns(5, gap="small")
            c1.metric("Transactions", statement.get("transactions", 0))
            c2.metric("Opening Cash", _format_money(statement.get("opening_cash")))
            c3.metric("Closing Cash", _format_money(statement.get("closing_cash")))
            c4.metric("Transfers", statement.get("transfers", 0))
            warning_count = len([item for item in statement.get("warnings", []) if item != "None"])
            c5.metric("Warnings", warning_count)

            d1, d2, d3, d4, d5 = st.columns(5, gap="small")
            d1.metric("BUY", statement.get("buy", 0))
            d2.metric("SELL", statement.get("sell", 0))
            d3.metric("Fees", statement.get("fees", 0))
            d4.metric("Taxes", statement.get("taxes", 0))
            d5.metric("Interest", statement.get("interest", 0))

            st.caption("Warnings: " + "; ".join(statement.get("warnings", ["None"])))
            st.caption(
                "Extraction: "
                + ("table rows" if statement.get("table_parsing_used") else "raw text fallback")
            )


def _render_transaction_breakdown(breakdown: dict) -> None:
    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown("**Transaction Breakdown**")

    if not breakdown:
        st.caption("No transaction groups found.")
        return

    preferred_order = [
        "BUY",
        "SELL",
        "POSITION TRANSFERS",
        "FX",
        "DEPOSITS",
        "CASH TRANSFERS",
        "FEES",
        "TAXES",
        "INTEREST",
        "UNKNOWN",
    ]
    labels = [label for label in preferred_order if label in breakdown]
    labels.extend(label for label in breakdown if label not in labels)

    for chunk_start in range(0, len(labels), 3):
        cols = st.columns(min(3, len(labels) - chunk_start), gap="small")
        for col, label in zip(cols, labels[chunk_start:chunk_start + 3]):
            group = breakdown[label]
            with col:
                st.metric(label, group.get("count", 0))
                items = group.get("items", [])
                for item in items[:6]:
                    st.caption(f"• {normalize_hebrew_display(item)}")
                if len(items) > 6:
                    st.caption(f"+{len(items) - 6} more")


def _render_readiness_scores(scores: dict) -> None:
    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown("**Import Readiness Score**")
    if not scores:
        st.caption("Readiness scores are not available.")
        return

    labels = [
        ("Parser Reliability", "parser_reliability"),
        ("Data Completeness", "data_completeness"),
        ("Cash Reconciliation", "cash_reconciliation"),
        ("Duplicate Detection", "duplicate_detection"),
        ("Transfer Detection", "transfer_detection"),
        ("Overall Readiness", "overall_import_readiness"),
    ]
    cols = st.columns(3, gap="small")
    for index, (label, key) in enumerate(labels):
        cols[index % 3].metric(label, f"{scores.get(key, 0):.0f}%")


def _render_import_risk_analysis(risks: list[dict]) -> None:
    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown("**Import Risk Analysis**")
    if not risks:
        st.caption("No risks detected.")
        return

    for risk in risks:
        level = risk.get("level")
        message = f"{risk.get('risk', 'Risk')} — {risk.get('detail', '')}"
        if level == "High":
            st.error(message)
        elif level == "Medium":
            st.warning(message)
        else:
            st.success(message)


def _render_internal_consistency(report: dict) -> None:
    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown("**Internal Consistency Validation**")
    if not report:
        st.caption("No consistency report is available.")
        return

    c1, c2, c3 = st.columns(3, gap="small")
    c1.metric("Rows Checked", report.get("rows_checked", 0))
    c2.metric("Review Rows", report.get("review_rows", 0))
    c3.metric("Status", report.get("status", "REVIEW"))

    checks = report.get("checks", [])
    review_checks = [item for item in checks if item.get("status") == "Review"]
    display_checks = review_checks or checks[:8]
    if display_checks:
        df = pd.DataFrame(display_checks).copy()
        if "issues" in df.columns:
            df["issues"] = df["issues"].apply(lambda value: "; ".join(value) if isinstance(value, list) else value)
        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True,
            height=min(360, 38 + len(df) * 35),
        )


def _render_monthly_continuity(report: dict) -> None:
    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown("**Monthly Continuity Validation**")
    checks = report.get("checks", []) if report else []
    if not checks:
        st.caption("Continuity requires at least two statements.")
        return

    df = pd.DataFrame(checks).copy()
    for col in ["previous_closing_cash", "current_opening_cash", "difference"]:
        if col in df.columns:
            df[col] = df[col].apply(_format_money)
    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True,
        height=min(300, 38 + len(df) * 35),
    )


def _render_holdings_timeline(timeline: list[dict]) -> None:
    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown("**Holdings Timeline**")
    if not timeline:
        st.caption("No holdings-affecting rows were detected.")
        return

    rows = []
    for item in timeline:
        row = {
            "Security": item.get("security"),
            "Ending Quantity": item.get("ending_quantity"),
        }
        for month in item.get("months", []):
            row[month.get("month", "Month")] = month.get("activity")
        rows.append(row)
    df = pd.DataFrame(rows)
    if "Ending Quantity" in df.columns:
        df["Ending Quantity"] = df["Ending Quantity"].apply(
            lambda value: "—" if pd.isna(value) else f"{value:g}"
        )
    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True,
        height=min(360, 38 + len(df) * 35),
    )


def _render_broker_coverage(coverage: dict) -> None:
    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown("**Broker Coverage Report**")
    if not coverage:
        st.caption("No broker coverage report is available.")
        return

    c1, c2, c3 = st.columns(3, gap="small")
    with c1:
        st.markdown("**Supported**")
        for item in coverage.get("supported", []):
            st.caption(f"✔ {item}")
    with c2:
        st.markdown("**Partially Supported**")
        for item in coverage.get("partially_supported", []):
            st.caption(f"⚠ {item}")
    with c3:
        st.markdown("**Not Yet Supported**")
        for item in coverage.get("not_yet_supported", []):
            st.caption(f"✖ {item}")


def _render_database_field_checklist(checklist: list[dict]) -> None:
    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown("**Future Database Import Field Checklist**")
    if not checklist:
        st.caption("No field checklist is available.")
        return

    df = pd.DataFrame(checklist)
    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True,
        height=min(360, 38 + len(df) * 35),
    )


def _render_cost_basis_workflow(workflow: dict) -> None:
    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown("**Cost Basis Needed for Transferred Positions**")
    if not workflow:
        st.caption("No cost-basis workflow is available.")
        return

    status = workflow.get("status", "NOT_REQUIRED")
    summary = workflow.get("summary", "")
    if status == "BLOCKING_INPUT_REQUIRED":
        st.warning(summary)
    else:
        st.success(summary)

    transfers = workflow.get("transfers", [])
    if transfers:
        for transfer in transfers:
            st.markdown(f"**{transfer.get('security', 'Transferred security')}**")
            c1, c2, c3 = st.columns(3, gap="small")
            c1.metric("Quantity", transfer.get("quantity", "—"))
            c2.metric("Reference Price", _format_money(transfer.get("reference_price")))
            c3.metric("Reference Value", _format_money(transfer.get("reference_market_value")))
            st.caption(transfer.get("why_required", "Cost basis is required before future import."))
            st.markdown("Required before import:")
            for item in workflow.get("requirements", []):
                st.caption(f"• {item}")


def _render_stress_test_summary(summary: dict) -> None:
    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown("**Stress Test Summary**")
    if not summary:
        st.caption("No stress test summary is available.")
        return

    metrics = [
        ("Statements", f"{summary.get('statements_successful', 0)} / {summary.get('statements_total', 0)}"),
        ("Parsed Rows", summary.get("parsed_rows", 0)),
        ("Parser Duplicates Removed", summary.get("duplicate_parser_rows_removed", 0)),
        ("Batch Duplicates", summary.get("duplicate_batch_rows", 0)),
        ("UNKNOWN", summary.get("unknown_rows", 0)),
        ("Transfers", summary.get("position_transfers", 0)),
        ("BUY", summary.get("buy_rows", 0)),
        ("TAX", summary.get("tax_rows", 0)),
        ("Status", summary.get("status", "REVIEW")),
    ]
    for chunk_start in range(0, len(metrics), 5):
        cols = st.columns(min(5, len(metrics) - chunk_start), gap="small")
        for col, (label, value) in zip(cols, metrics[chunk_start:chunk_start + 5]):
            col.metric(label, value)


def _render_transaction_explanations(explanations: list[dict]) -> None:
    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown("**Transaction Explanation**")

    if not explanations:
        st.caption("No parsed transactions to explain.")
        return

    display_df = _normalize_display_df(pd.DataFrame(explanations))
    for col in ["execution_price", "amount", "fee", "tax", "cash_balance_after"]:
        if col in display_df.columns:
            display_df[col] = display_df[col].apply(_format_money)
    if "quantity" in display_df.columns:
        display_df["quantity"] = display_df["quantity"].apply(
            lambda value: "—" if pd.isna(value) or value is None else f"{value:g}"
        )

    display_cols = [
        "date",
        "source_file",
        "original_broker_text_readable",
        "readable_interpretation",
        "normalized_type",
        "security",
        "quantity",
        "execution_price",
        "amount",
        "cash_impact",
        "holdings",
        "confidence",
        "explanation",
    ]
    display_cols = [col for col in display_cols if col in display_df.columns]
    renamed_df = display_df[display_cols].rename(columns={
        "original_broker_text_readable": "Original Broker Row",
        "readable_interpretation": "Readable Interpretation",
        "normalized_type": "Type",
        "cash_impact": "Cash Impact",
        "holdings": "Holdings",
        "execution_price": "Execution Price",
    })

    st.dataframe(
        renamed_df,
        use_container_width=True,
        hide_index=True,
        height=min(520, 38 + len(renamed_df) * 35),
    )


def _render_parser_decisions(decisions: list[dict]) -> None:
    with st.expander("Parser Decisions", expanded=False):
        if not decisions:
            st.caption("No parser decisions available.")
            return

        display_df = _normalize_display_df(pd.DataFrame(decisions))
        if "regex_matches" in display_df.columns:
            display_df["regex_matches"] = display_df["regex_matches"].apply(
                lambda value: normalize_hebrew_display(json.dumps(value, ensure_ascii=False))
                if isinstance(value, dict)
                else normalize_hebrew_display(value)
            )
        st.dataframe(
            display_df,
            use_container_width=True,
            hide_index=True,
            height=min(460, 38 + len(display_df) * 35),
        )


def _render_validation_block(validation: dict) -> None:
    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown("**Validation**")

    v1, v2, v3, v4, v5 = st.columns(5, gap="small")
    v1.metric("Expected Rows", validation.get("expected_broker_rows", 0))
    v2.metric("Parsed Rows", validation.get("parsed_rows", 0))
    v3.metric("Ignored Rows", validation.get("ignored_rows", 0))
    v4.metric("Duplicates Removed", validation.get("duplicate_rows_removed", 0))
    v5.metric("Final Transactions", validation.get("final_transactions", 0))

    e1, e2, e3, e4 = st.columns(4, gap="small")
    e1.metric("Fallback Parsing", "Yes" if validation.get("fallback_parsing_used") else "No")
    e2.metric("Table Parsing", "Yes" if validation.get("table_parsing_used") else "No")
    e3.metric("Raw Candidates", validation.get("raw_candidate_rows", 0))
    e4.metric("Validation", validation.get("status", "REVIEW"))


def _render_readiness_checklist(checklist: list[dict]) -> None:
    if not checklist:
        return

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown("**Import Readiness Checklist**")
    for item in checklist:
        status = item.get("status")
        marker = {
            "pass": "✔",
            "warn": "⚠",
            "disabled": "⏸",
            "neutral": "•",
        }.get(status, "•")
        line = f"{marker} {item.get('label', '')}"
        detail = item.get("detail", "")
        if status == "pass":
            st.success(f"{line} — {detail}")
        elif status == "warn":
            st.warning(f"{line} — {detail}")
        elif status == "disabled":
            st.info(f"{line} — {detail}")
        else:
            st.caption(f"{line} — {detail}")


def _render_ready_to_import(
    summary: dict,
    reconciliation: dict,
    review_count: int,
    analysis: dict | None = None,
    dry_run: dict | None = None,
) -> None:
    score = reconciliation.get("confidence_score", 0) if reconciliation else 0
    duplicate_count = summary.get("duplicate_rows", 0)
    importable_count = summary.get("importable_rows", summary.get("new_rows", 0))
    low_confidence = score < 90
    analysis = analysis or {}
    dry_run = dry_run or {}
    verdict = analysis.get("final_verdict", {})
    simple_status = verdict.get("simple_status") or "READY AFTER REVIEW"
    simple_reason = verdict.get("simple_reason") or "Review the checklist before enabling import."

    st.markdown('<div class="section-title">Ready to Import</div>', unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4, gap="small")
    c1.metric("Reconciliation", f"{score:.0f}%")
    c2.metric("Importable Rows", importable_count)
    c3.metric("Duplicates", duplicate_count)
    c4.metric("Manual Review", review_count)
    t1, t2 = st.columns(2, gap="small")
    t1.metric("Position Transfers", summary.get("position_transfer_count", 0))
    t2.metric("Cash Transfers", summary.get("cash_transfer_count", 0))

    if simple_status == "READY":
        st.success(f"{simple_status} — {simple_reason}")
    elif simple_status == "NOT READY":
        st.error(f"{simple_status} — {simple_reason}")
    else:
        st.warning(f"{simple_status} — {simple_reason}")

    if low_confidence or review_count:
        insight_card(
            "Not ready for database import",
            "Resolve manual review rows and reconciliation warnings before enabling real imports.",
            "danger",
        )
    elif duplicate_count:
        insight_card(
            "Duplicates excluded from default preview",
            "Duplicate rows are visible for review but should not be imported twice.",
            "warning",
        )
    else:
        insight_card(
            "Preview checks passed",
            "The parsed batch is ready for a future controlled database import flow.",
            "success",
        )

    _render_readiness_checklist(analysis.get("readiness_checklist", []))
    _render_dry_run_result(dry_run)
    st.button("Database Import Coming Soon", disabled=True, use_container_width=True)
    st.caption("Preview only. No database writes are available from this workflow.")


def _render_dry_run_result(dry_run: dict) -> None:
    if not dry_run:
        return

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown("**Import Dry Run**")

    skipped = dry_run.get("skipped", [])
    blockers = dry_run.get("manual_review_blockers", [])
    duplicate_count = dry_run.get("estimated_duplicates", 0)
    unknown_count = sum(
        1
        for item in skipped
        if item.get("transaction", {}).get("normalized_type") == "UNKNOWN"
    )

    c1, c2, c3, c4, c5, c6 = st.columns(6, gap="small")
    c1.metric("Would Insert", dry_run.get("estimated_insert_count", 0))
    c2.metric("Blocked", len(blockers))
    c3.metric("Manual Review", len(blockers))
    c4.metric("Duplicates", duplicate_count)
    c5.metric("Unknown", unknown_count)
    c6.metric("Skipped", len(skipped))

    if blockers:
        st.warning("Some rows need review before they can be imported.")
        blocker_df = pd.DataFrame(blockers)
        display_cols = [
            "severity",
            "category",
            "title",
            "description",
            "affected_transaction",
            "recommended_action",
        ]
        display_cols = [col for col in display_cols if col in blocker_df.columns]
        st.dataframe(
            _normalize_display_df(blocker_df[display_cols].copy()),
            use_container_width=True,
            hide_index=True,
            height=min(300, 38 + len(blocker_df) * 35),
        )


def _render_session_review_objects(
    manual_review_items: list[dict],
    cost_basis_requests: list[dict],
    validation_results: list[dict],
) -> None:
    if manual_review_items:
        st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
        _panel_start("Structured Manual Review", meta=f"{len(manual_review_items)} item(s)")
        review_df = pd.DataFrame(manual_review_items)
        review_cols = [
            "severity",
            "category",
            "title",
            "description",
            "affected_transaction",
            "recommended_action",
            "resolved",
        ]
        review_cols = [col for col in review_cols if col in review_df.columns]
        st.dataframe(
            _normalize_display_df(review_df[review_cols].copy()),
            use_container_width=True,
            hide_index=True,
            height=min(360, 38 + len(review_df) * 35),
        )
        _panel_end()

    if cost_basis_requests:
        st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
        _panel_start("Cost Basis Requests", meta=f"{len(cost_basis_requests)} transfer(s)")
        cost_df = pd.DataFrame(cost_basis_requests)
        cost_cols = [
            "security_name",
            "security_id",
            "quantity",
            "currency",
            "requires_cost_basis",
            "requires_purchase_date",
            "status",
            "transaction_id",
        ]
        cost_cols = [col for col in cost_cols if col in cost_df.columns]
        st.dataframe(
            _normalize_display_df(cost_df[cost_cols].copy()),
            use_container_width=True,
            hide_index=True,
            height=min(300, 38 + len(cost_df) * 35),
        )
        _panel_end()

    if validation_results:
        st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
        _panel_start("Validation Results", meta=f"{len(validation_results)} rule(s)")
        validation_df = pd.DataFrame(validation_results)
        if "affected_rows" in validation_df.columns:
            validation_df["affected_rows"] = validation_df["affected_rows"].apply(
                lambda value: ", ".join(value) if isinstance(value, list) else value
            )
        validation_cols = [
            "rule",
            "status",
            "severity",
            "message",
            "affected_rows",
        ]
        validation_cols = [col for col in validation_cols if col in validation_df.columns]
        st.dataframe(
            _normalize_display_df(validation_df[validation_cols].copy()),
            use_container_width=True,
            hide_index=True,
            height=min(320, 38 + len(validation_df) * 35),
        )
        _panel_end()


def _render_debug(result: dict, rows: list[dict]) -> None:
    debug = result.get("debug", {})
    files_debug = debug.get("files", {})

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    st.markdown('<div class="section-title">Debug / Investigation</div>', unsafe_allow_html=True)

    with st.expander("PDF extraction, tables, and regex diagnostics", expanded=False):
        for source_file, payload in files_debug.items():
            st.markdown(f"### {source_file}")

            p1, p2, p3, p4 = st.columns(4, gap="small")
            p1.metric("Pages", payload.get("page_count", 0))
            p2.metric("Section Found", "Yes" if payload.get("section_found") else "No")
            p3.metric("Detection", payload.get("detection_method", "—") or "—")
            p4.metric("Candidate Lines", len(payload.get("detected_transaction_lines", [])))

            page_lengths = payload.get("page_text_lengths", [])
            if page_lengths:
                st.caption("Extracted text length per page")
                st.dataframe(
                    pd.DataFrame(page_lengths),
                    use_container_width=True,
                    hide_index=True,
                    height=min(220, 38 + len(page_lengths) * 35),
                )

            section_hits = payload.get("section_hits", [])
            st.caption("Transaction section detection")
            if section_hits:
                st.dataframe(
                    pd.DataFrame(section_hits),
                    use_container_width=True,
                    hide_index=True,
                    height=min(220, 38 + len(section_hits) * 35),
                )
            else:
                st.info('No exact or fuzzy "פירוט תנועות" section marker was detected.')

            first_lines = payload.get("first_50_extracted_lines", [])
            st.caption("First 50 extracted lines")
            st.text("\n".join(first_lines) if first_lines else "No extracted lines available.")

            candidate_lines = payload.get("detected_transaction_lines", [])
            st.caption(f"Detected candidate transaction lines ({len(candidate_lines)})")
            st.text(
                "\n".join(candidate_lines[:150])
                if candidate_lines
                else "No transaction-like candidate lines detected."
            )

            regex_diagnostics = payload.get("regex_diagnostics", [])
            st.caption("Regex diagnostics for candidate lines")
            if regex_diagnostics:
                regex_df = _normalize_display_df(pd.DataFrame(regex_diagnostics).copy())
                if "numeric_values" in regex_df.columns:
                    regex_df["numeric_values"] = regex_df["numeric_values"].apply(
                        lambda value: json.dumps(value, ensure_ascii=False)
                    )
                st.dataframe(
                    regex_df,
                    use_container_width=True,
                    hide_index=True,
                    height=min(460, 38 + len(regex_df) * 35),
                )
            else:
                st.info("No candidate lines were available for regex diagnostics.")

            table_diagnostics = payload.get("table_diagnostics", [])
            st.caption("Table extraction diagnostics")
            if table_diagnostics:
                table_summary = []
                for page_info in table_diagnostics:
                    for table in page_info.get("tables", []):
                        table_summary.append({
                            "page": page_info.get("page"),
                            "table_index": table.get("table_index"),
                            "row_count": table.get("row_count"),
                            "column_count": table.get("column_count"),
                        })
                if table_summary:
                    st.dataframe(
                        pd.DataFrame(table_summary),
                        use_container_width=True,
                        hide_index=True,
                        height=min(260, 38 + len(table_summary) * 35),
                    )
                else:
                    st.info("pdfplumber did not extract tables from this file.")

                for page_info in table_diagnostics:
                    for table in page_info.get("tables", [])[:3]:
                        st.markdown(
                            f"Page {page_info.get('page')} · Table {table.get('table_index')} preview"
                        )
                        preview_rows = table.get("preview_rows", [])
                        if preview_rows:
                            st.dataframe(
                                pd.DataFrame(preview_rows),
                                use_container_width=True,
                                hide_index=True,
                                height=min(220, 38 + len(preview_rows) * 35),
                            )
            else:
                st.info("No table diagnostics available.")

            raw_text = payload.get("raw_extracted_text", "")
            st.caption("Raw text extracted by pdfplumber")
            st.text(raw_text or "No raw extracted text available.")

        if rows:
            debug_df = pd.DataFrame(rows)
            debug_cols = [c for c in _DEBUG_COLUMNS if c in debug_df.columns]
            if debug_cols:
                debug_display = _normalize_display_df(debug_df[debug_cols].copy())
                if "regex_matches" in debug_display.columns:
                    debug_display["regex_matches"] = debug_display["regex_matches"].apply(
                        lambda value: normalize_hebrew_display(json.dumps(value, ensure_ascii=False))
                        if isinstance(value, dict)
                        else normalize_hebrew_display(value)
                    )
                st.markdown("Parsed-row classification detail")
                st.dataframe(
                    debug_display,
                    use_container_width=True,
                    hide_index=True,
                    height=min(420, 38 + len(debug_display) * 35),
                )


def _render_imports_legacy() -> None:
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

    audit_review_rows = [row for row in rows if row.get("requires_review")]
    if audit_review_rows:
        insight_card(
            "Manual review required",
            f"{len(audit_review_rows)} row(s) have Medium or Low confidence. They remain visible below "
            "and should be resolved before enabling any database import.",
            "danger",
        )

    duplicate_rows = summary.get("duplicate_rows", 0)
    if duplicate_rows:
        insight_card(
            "Duplicate rows detected",
            f"{duplicate_rows} row(s) repeat an existing fingerprint in the current uploaded batch. "
            "They are hidden from the default preview but remain available in Show all rows.",
            "warning",
        )

    _render_reconciliation_summary(result.get("reconciliation", {}))

    preview_mode = st.radio(
        "Preview rows",
        ["Show all rows", "Show importable rows only"],
        index=1,
        horizontal=True,
    )
    show_all_rows = preview_mode == "Show all rows"
    visible_rows = filter_import_preview_rows(rows, show_all_rows=show_all_rows)
    _render_duplicate_rows_panel(summary, show_all_rows=show_all_rows)

    raw_df = pd.DataFrame(rows)
    df = pd.DataFrame(visible_rows)
    display_cols = [c for c in _PREVIEW_COLUMNS if c in df.columns]
    display_df = _normalize_display_df(df[display_cols].copy()) if display_cols else pd.DataFrame()

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    _panel_start(
        "Parsed Statement Preview",
        meta=f"{len(display_df)} shown / {len(rows)} parsed across {len(files)} files",
    )
    if display_df.empty:
        st.info("No rows match the current preview filter. Switch to Show all rows to inspect duplicates.")
    else:
        st.dataframe(
            _style_preview_df(display_df),
            use_container_width=True,
            hide_index=True,
            height=min(560, 38 + len(display_df) * 35),
        )
    _panel_end()

    if "requires_review" in raw_df.columns:
        review_df = raw_df[raw_df["requires_review"].fillna(False).astype(bool)]
    elif "normalized_type" in raw_df.columns:
        review_df = raw_df[raw_df["normalized_type"] == "UNKNOWN"]
    else:
        review_df = pd.DataFrame()

    if not review_df.empty:
        st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
        _panel_start("Manual Review Rows", meta=f"{len(review_df)} need review")
        review_cols = [
            "date",
            "source_file",
            "confidence",
            "raw_action",
            "normalized_type",
            "amount",
            "quantity",
            "audit_notes",
            "classification_reason",
            "notes",
            "source_line",
        ]
        review_cols = [c for c in review_cols if c in review_df.columns]
        st.dataframe(
            _normalize_display_df(review_df[review_cols]),
            use_container_width=True,
            hide_index=True,
            height=min(360, 38 + len(review_df) * 35),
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


def render_imports() -> None:
    _render_page_header()

    insight_card(
        "Preview only",
        "No transactions are imported into the portfolio. This page parses broker PDFs "
        "and shows the reconciliation impact for review.",
        "warning",
    )

    st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
    upload_tab, preview_tab, audit_tab, ready_tab = st.tabs(_WIZARD_STEPS)

    with upload_tab:
        st.markdown('<div class="section-title">Upload Statements</div>', unsafe_allow_html=True)
        broker = st.selectbox("Broker", list(SUPPORTED_BROKERS.keys()))
        uploaded_files = st.file_uploader(
            "Upload monthly statements (PDF)",
            type=["pdf"],
            accept_multiple_files=True,
            help="Select one or more Excellence / Xnes monthly statement PDFs.",
        )
        _render_import_history()

        if not uploaded_files:
            st.markdown('<div class="section-title">How it works</div>', unsafe_allow_html=True)
            st.markdown(
                """
                1. Select one or more monthly Excellence / Xnes PDF statements.
                2. Review parsed transactions and duplicate filtering.
                3. Audit reconciliation, confidence, and manual-review rows.
                4. Confirm readiness. Database import remains disabled.
                """
            )

    if not uploaded_files:
        with preview_tab:
            _render_waiting_state("Step 2 Preview")
        with audit_tab:
            _render_waiting_state("Step 3 Audit & Reconciliation")
        with ready_tab:
            _render_waiting_state("Step 4 Ready to Import")
            st.button("Database Import Coming Soon", disabled=True, use_container_width=True)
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

    if not result.get("success"):
        with preview_tab:
            st.error(result.get("error") or "Failed to parse statements.")
            for warning in result.get("warnings", []):
                st.warning(warning)
            _render_debug(result, result.get("rows", []))
        with audit_tab:
            _render_waiting_state("Audit & Reconciliation")
        with ready_tab:
            _render_waiting_state("Ready to Import")
            st.button("Database Import Coming Soon", disabled=True, use_container_width=True)
        return

    session = _session_payload(result)
    rows = session.get("transactions", result.get("rows", []))
    summary = session.get("summary", result.get("summary", {}))
    files = session.get("uploaded_files", result.get("files", []))
    statement_reconciliation = session.get("reconciliation", result.get("reconciliation", {}))
    analysis = session.get("analysis", result.get("analysis", {}))
    dry_run = session.get("dry_run", result.get("dry_run", {}))
    recon = build_reconciliation_summary(rows)
    manual_review_items = session.get("manual_review_items", [])
    cost_basis_requests = session.get("cost_basis_requests", [])
    validation_results = session.get("validation_results", [])
    audit_review_rows = [row for row in rows if row.get("requires_review")]
    duplicate_rows = summary.get("duplicate_rows", 0)

    raw_df = pd.DataFrame(rows)
    if "requires_review" in raw_df.columns:
        review_df = raw_df[raw_df["requires_review"].fillna(False).astype(bool)]
    elif "normalized_type" in raw_df.columns:
        review_df = raw_df[raw_df["normalized_type"] == "UNKNOWN"]
    else:
        review_df = pd.DataFrame()

    with preview_tab:
        for warning in result.get("warnings", []):
            st.warning(warning)

        _render_executive_import_summary(
            broker=broker,
            summary=summary,
            analysis=analysis,
            files=files,
        )
        _render_import_analysis(result)

        if not rows:
            st.info("No transaction rows detected in the uploaded PDFs.")
        else:
            if duplicate_rows:
                insight_card(
                    "Duplicate rows detected",
                    f"{duplicate_rows} row(s) repeat an existing fingerprint in the current uploaded batch. "
                    "They are hidden from the default preview but remain available in Show all rows.",
                    "warning",
                )

            preview_mode = st.radio(
                "Preview rows",
                ["Show all rows", "Show importable rows only"],
                index=1,
                horizontal=True,
            )
            show_all_rows = preview_mode == "Show all rows"
            visible_rows = filter_import_preview_rows(rows, show_all_rows=show_all_rows)
            _render_duplicate_rows_panel(summary, show_all_rows=show_all_rows)

            df = pd.DataFrame(visible_rows)
            display_cols = [c for c in _PREVIEW_COLUMNS if c in df.columns]
            display_df = _normalize_display_df(df[display_cols].copy()) if display_cols else pd.DataFrame()

            st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
            _panel_start(
                "Parsed Statement Preview",
                meta=f"{len(display_df)} shown / {len(rows)} parsed across {len(files)} files",
            )
            if display_df.empty:
                st.info("No rows match the current preview filter. Switch to Show all rows to inspect duplicates.")
            else:
                st.dataframe(
                    _style_preview_df(display_df),
                    use_container_width=True,
                    hide_index=True,
                    height=min(560, 38 + len(display_df) * 35),
                )
            _panel_end()

    with audit_tab:
        st.markdown('<div class="section-title">Audit & Reconciliation</div>', unsafe_allow_html=True)
        a1, a2, a3, a4 = st.columns(4, gap="small")
        a1.metric("Confidence", f"{statement_reconciliation.get('confidence_score', 0):.0f}%")
        a2.metric("Duplicates", duplicate_rows)
        a3.metric("Manual Review", len(manual_review_items) or len(audit_review_rows))
        a4.metric("UNKNOWN", summary.get("unknown_count", 0))

        t1, t2, t3, t4 = st.columns(4, gap="small")
        t1.metric("Position Transfers", summary.get("position_transfer_count", 0))
        t2.metric("Cash Transfers", summary.get("cash_transfer_count", 0))
        t3.metric("Transfer In", summary.get("position_transfer_in_count", 0))
        t4.metric("Transfer Out", summary.get("position_transfer_out_count", 0))

        r1, r2, r3, r4 = st.columns(4, gap="small")
        r1.metric("Trade Rows", recon["trade_rows"])
        r2.metric("Est. Cash Delta", f"₪{recon['estimated_cash_delta']:,.2f}")
        r3.metric("Est. Fees", f"₪{recon['estimated_fees']:,.2f}")
        r4.metric("Est. Taxes", f"₪{recon['estimated_taxes']:,.2f}")

        if manual_review_items or audit_review_rows:
            insight_card(
                "Manual review required",
                f"{len(manual_review_items) or len(audit_review_rows)} review item(s) remain visible below "
                "and should be resolved before enabling any database import.",
                "danger",
            )

        if statement_reconciliation.get("confidence_score", 0) < 90:
            insight_card(
                "Low confidence",
                "The confidence score is below the recommended threshold for database import readiness.",
                "warning",
            )

        _render_reconciliation_summary(statement_reconciliation)
        _render_session_review_objects(
            manual_review_items=manual_review_items,
            cost_basis_requests=cost_basis_requests,
            validation_results=validation_results,
        )

        if not review_df.empty:
            st.markdown('<div class="gap-sm"></div>', unsafe_allow_html=True)
            _panel_start("Manual Review Rows", meta=f"{len(review_df)} need review")
            review_cols = [
                "date",
                "source_file",
                "confidence",
                "raw_action",
                "normalized_type",
                "amount",
                "quantity",
                "audit_notes",
                "classification_reason",
                "notes",
                "source_line",
            ]
            review_cols = [c for c in review_cols if c in review_df.columns]
            st.dataframe(
                _normalize_display_df(review_df[review_cols]),
                use_container_width=True,
                hide_index=True,
                height=min(360, 38 + len(review_df) * 35),
            )
            _panel_end()
        else:
            st.success("No manual-review rows detected in this preview batch.")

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

    with ready_tab:
        _render_ready_to_import(
            summary=summary,
            reconciliation=statement_reconciliation,
            review_count=len(manual_review_items) or len(audit_review_rows),
            analysis=analysis,
            dry_run=dry_run,
        )
