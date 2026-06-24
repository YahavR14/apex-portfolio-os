"""
Broker statement import orchestration (preview-only phase).

No database writes. Parses uploaded statements and returns reconciliation preview.
"""

from __future__ import annotations

from typing import Any

from services.broker_imports.excellence_parser import NORMALIZED_TYPES, parse_excellence_pdf


SUPPORTED_BROKERS = {
    "Excellence / Xnes": "excellence",
}

BROKER_PARSERS = {
    "excellence": parse_excellence_pdf,
}


def _empty_payload(error: str | None = None) -> dict[str, Any]:
    return {
        "success": error is None,
        "error": error,
        "rows": [],
        "summary": _build_type_summary([]),
        "warnings": [],
        "files": [],
        "debug": {},
    }


def _build_type_summary(rows: list[dict]) -> dict[str, Any]:
    counts = {item: 0 for item in NORMALIZED_TYPES}
    for row in rows:
        ntype = row.get("normalized_type", "UNKNOWN")
        counts[ntype] = counts.get(ntype, 0) + 1

    return {
        "total_rows": len(rows),
        **{key.lower() + "_count": counts.get(key, 0) for key in NORMALIZED_TYPES},
        "buy_count": counts.get("BUY", 0),
        "sell_count": counts.get("SELL", 0),
        "deposit_count": counts.get("DEPOSIT", 0),
        "withdrawal_count": counts.get("WITHDRAWAL", 0),
        "fee_count": counts.get("FEE", 0),
        "tax_count": counts.get("TAX", 0),
        "interest_count": counts.get("INTEREST", 0),
        "fx_conversion_count": counts.get("FX_CONVERSION", 0),
        "benefit_count": counts.get("BENEFIT", 0),
        "cash_adjustment_count": counts.get("CASH_ADJUSTMENT", 0),
        "unknown_count": counts.get("UNKNOWN", 0),
    }


def parse_broker_statement(
    pdf_bytes: bytes,
    broker: str = "Excellence / Xnes",
    source_file: str = "",
) -> dict[str, Any]:
    """
    Parse a broker PDF and return a preview payload.

    Parameters
    ----------
    pdf_bytes : raw PDF file bytes
    broker    : broker identifier (Excellence / Xnes only for now)

    Returns
    -------
    dict with keys: success, rows, summary, warnings, error
    """
    if not pdf_bytes:
        return _empty_payload("Empty file uploaded.")

    broker_key = SUPPORTED_BROKERS.get(broker)
    parser = BROKER_PARSERS.get(broker_key or "")
    if parser is None:
        return _empty_payload(f"Broker '{broker}' is not supported yet.")

    try:
        result = parser(pdf_bytes)
        result["broker"] = broker
        result["source_file"] = source_file
        for row in result.get("rows", []):
            row["source_file"] = source_file
        return result
    except ImportError as exc:
        return _empty_payload(str(exc))
    except Exception as exc:
        return _empty_payload(f"Failed to parse PDF: {exc}")


def parse_broker_statements(
    uploaded_files: list[dict[str, Any]],
    broker: str = "Excellence / Xnes",
) -> dict[str, Any]:
    """
    Parse several broker PDFs and merge them into one preview payload.

    uploaded_files items must contain: name, bytes.
    """
    if not uploaded_files:
        return _empty_payload("No files uploaded.")

    all_rows: list[dict] = []
    warnings: list[str] = []
    file_results: list[dict[str, Any]] = []
    debug: dict[str, Any] = {"files": {}}
    any_success = False

    for item in uploaded_files:
        source_file = item.get("name", "statement.pdf")
        pdf_bytes = item.get("bytes", b"")
        result = parse_broker_statement(
            pdf_bytes,
            broker=broker,
            source_file=source_file,
        )
        rows = result.get("rows", [])
        all_rows.extend(rows)
        any_success = any_success or bool(result.get("success"))

        for warning in result.get("warnings", []):
            warnings.append(f"{source_file}: {warning}")

        if result.get("error"):
            warnings.append(f"{source_file}: {result['error']}")

        file_results.append({
            "source_file": source_file,
            "success": result.get("success", False),
            "error": result.get("error"),
            "rows": len(rows),
            "section_found": result.get("section_found", False),
            "detection_method": result.get("detection_method", ""),
        })
        debug["files"][source_file] = {
            "raw_extracted_text": result.get("text_preview", ""),
            "detected_transaction_lines": result.get("detected_transaction_lines", []),
            "classification": result.get("debug", {}).get("classification", []),
            "parser_debug": result.get("debug", {}),
        }

    return {
        "success": any_success,
        "error": None if any_success else "No files could be parsed.",
        "rows": all_rows,
        "summary": _build_type_summary(all_rows),
        "warnings": warnings,
        "files": file_results,
        "broker": broker,
        "debug": debug,
    }


def build_reconciliation_summary(rows: list[dict]) -> dict[str, Any]:
    """
    Aggregate how parsed rows would affect holdings vs cash ledger (preview).
    """
    holdings_delta = 0
    cash_delta = 0.0
    fees_total = 0.0
    taxes_total = 0.0
    unknown_rows = 0

    for row in rows:
        ntype = row.get("normalized_type", "UNKNOWN")
        if ntype == "UNKNOWN":
            unknown_rows += 1
        if ntype in {"BUY", "SELL"}:
            holdings_delta += 1
        row_cash_delta = row.get("cash_delta")
        if isinstance(row_cash_delta, (int, float)):
            cash_delta += row_cash_delta
        elif ntype in {
            "DEPOSIT", "WITHDRAWAL", "FEE", "TAX", "INTEREST",
            "BENEFIT", "FX_CONVERSION", "CASH_ADJUSTMENT",
        }:
            amt = row.get("amount")
            if isinstance(amt, (int, float)):
                cash_delta += amt
        fee = row.get("fee")
        tax = row.get("tax")
        if isinstance(fee, (int, float)):
            fees_total += fee
        if isinstance(tax, (int, float)):
            taxes_total += tax

    return {
        "trade_rows": holdings_delta,
        "estimated_cash_delta": cash_delta,
        "estimated_fees": fees_total,
        "estimated_taxes": taxes_total,
        "unknown_rows": unknown_rows,
        "requires_review": unknown_rows > 0,
    }
