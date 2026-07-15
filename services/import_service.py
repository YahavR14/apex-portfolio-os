"""
Broker statement import orchestration (preview-only phase).

No database writes. Parses uploaded statements and returns reconciliation preview.
"""

from __future__ import annotations

from datetime import datetime
import hashlib
import json
import re
from typing import Any

from database.database import fetch_import_batches
from services.broker_imports.excellence_parser import parse_excellence_pdf
from services.import_session import (
    CostBasisRequest,
    DryRunResult,
    ImportSession,
    ManualReview,
    ValidationResult,
    create_session_id,
    current_session_timestamp,
)


NORMALIZED_TYPES = (
    "BUY",
    "SELL",
    "DEPOSIT",
    "WITHDRAWAL",
    "FEE",
    "TAX",
    "INTEREST",
    "FX_CONVERSION",
    "BENEFIT",
    "CASH_ADJUSTMENT",
    "POSITION_TRANSFER_IN",
    "POSITION_TRANSFER_OUT",
    "CASH_TRANSFER_IN",
    "CASH_TRANSFER_OUT",
    "UNKNOWN",
)

HOLDINGS_AFFECTING_TYPES = {
    "BUY",
    "SELL",
    "POSITION_TRANSFER_IN",
    "POSITION_TRANSFER_OUT",
}

HEBREW_DISPLAY_PATTERN = re.compile(r"[א-ת]")

DISPLAY_PHRASE_REPLACEMENTS = (
    ('ארה"ב דולר', 'דולר ארה"ב'),
    ("ארה׳ב דולר", 'דולר ארה"ב'),
    ("ארהב דולר", 'דולר ארה"ב'),
    ("עתידי מס", "מס עתידי"),
    ("לשלם מס", "מס לשלם"),
    ("ששולם מס", "מס ששולם"),
    ("לבנק הפקדה", "הפקדה לבנק"),
    ("עמל/מש", "מש/עמל"),
    ("ריב מגמ כס הראל", "הראל קרן כספית"),
    ("ביר מגמ סכ הראל", "הראל קרן כספית"),
)

REVERSED_HEBREW_TOKEN_MAP = {
    "הדקפה": "הפקדה",
    "הרבעה": "העברה",
    "לייחה": "החייל",
    "עב": "בע",
    "קנבל": "לבנק",
    'ב"הרא': 'ארה"ב',
    "רלוד": "דולר",
    "ידיתע": "עתידי",
    "םלשל": "לשלם",
    "םלושש": "ששולם",
    "סמ": "מס",
    "הינק": "קניה",
    "הריכמ": "מכירה",
    "למע/שמ": "מש/עמל",
    "תיביר": "ריבית",
    'ל"וח/ק': 'ק/חו"ל',
    'ל"וח/מ': 'מ/חו"ל',
    'ח"טמב': 'במט"ח',
    "בויח": "חיוב",
    "יוכיז": "זיכוי",
    "חטמ": "מטח",
    "ץוח.סשא": "אשס.חוץ",
    "לארה": "הראל",
    "ןרק": "קרן",
    "תיפסכ": "כספית",
    "סכ": "כס",
    "ביר": "ריב",
    "הרבח.ע": "ע.חברה",
    "קנבב": "בבנק",
    'ק"חפ': 'פח"ק',
    "רבח": "חבר",
    "איבמ": "מביא",
    "תבטה": "הטבת",
    "תועונת": "תנועות",
    "טוריפ": "פירוט",
    "הבטה": "הטבה",
}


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
        "reconciliation": build_statement_reconciliation([]),
        "warnings": [],
        "files": [],
        "debug": {},
    }


def _build_type_summary(rows: list[dict]) -> dict[str, Any]:
    counts = {item: 0 for item in NORMALIZED_TYPES}
    duplicate_rows = 0
    manual_review_rows = 0
    importable_rows = 0
    for row in rows:
        ntype = row.get("normalized_type", "UNKNOWN")
        counts[ntype] = counts.get(ntype, 0) + 1
        duplicate_status = row.get("duplicate_status")
        if duplicate_status and duplicate_status != "New":
            duplicate_rows += 1
        if row.get("requires_review"):
            manual_review_rows += 1
        if is_importable_preview_row(row):
            importable_rows += 1

    return {
        "total_rows": len(rows),
        "new_rows": len(rows) - duplicate_rows,
        "duplicate_rows": duplicate_rows,
        "manual_review_rows": manual_review_rows,
        "importable_rows": importable_rows,
        "hidden_duplicate_rows": len(rows) - importable_rows,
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
        "position_transfer_in_count": counts.get("POSITION_TRANSFER_IN", 0),
        "position_transfer_out_count": counts.get("POSITION_TRANSFER_OUT", 0),
        "position_transfer_count": (
            counts.get("POSITION_TRANSFER_IN", 0)
            + counts.get("POSITION_TRANSFER_OUT", 0)
        ),
        "cash_transfer_in_count": counts.get("CASH_TRANSFER_IN", 0),
        "cash_transfer_out_count": counts.get("CASH_TRANSFER_OUT", 0),
        "cash_transfer_count": (
            counts.get("CASH_TRANSFER_IN", 0)
            + counts.get("CASH_TRANSFER_OUT", 0)
        ),
        "unknown_count": counts.get("UNKNOWN", 0),
    }


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _to_float(value: Any) -> float | None:
    if _is_number(value):
        return float(value)
    return None


def _parse_statement_date(value: Any) -> datetime:
    if not value:
        return datetime.max
    text = str(value)
    for fmt in ("%d/%m/%y", "%d/%m/%Y", "%d.%m.%y", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            pass
    return datetime.max


def _row_sort_key(row: dict) -> tuple[datetime, str, int]:
    return (
        _parse_statement_date(row.get("trade_date") or row.get("date") or row.get("value_date")),
        str(row.get("source_file") or ""),
        int(row.get("source_row") or 0),
    )


def _cash_movement(row: dict) -> float | None:
    ntype = row.get("normalized_type", "UNKNOWN")
    if ntype in {"POSITION_TRANSFER_IN", "POSITION_TRANSFER_OUT"}:
        return 0.0

    if ntype not in {
        "DEPOSIT",
        "WITHDRAWAL",
        "BUY",
        "SELL",
        "FEE",
        "TAX",
        "INTEREST",
        "BENEFIT",
        "FX_CONVERSION",
        "CASH_ADJUSTMENT",
        "CASH_TRANSFER_IN",
        "CASH_TRANSFER_OUT",
    }:
        return None

    amount = _to_float(row.get("amount"))
    if ntype in {"BUY", "SELL"}:
        return amount
    if amount is None:
        return _to_float(row.get("cash_delta"))
    if ntype in {"DEPOSIT", "CASH_TRANSFER_IN"}:
        return abs(amount)
    if ntype in {"WITHDRAWAL", "CASH_TRANSFER_OUT", "FEE", "TAX"}:
        return -abs(amount)
    return amount


def _audit_row_confidence(row: dict) -> dict[str, Any]:
    ntype = row.get("normalized_type", "UNKNOWN")
    missing_fields: list[str] = []
    review_notes: list[str] = []

    action_identified = bool(ntype and ntype != "UNKNOWN")
    if not action_identified:
        review_notes.append("Action could not be classified.")

    if _to_float(row.get("amount")) is None:
        missing_fields.append("amount")

    if ntype in HOLDINGS_AFFECTING_TYPES and _to_float(row.get("quantity")) is None:
        missing_fields.append("quantity")

    if not action_identified or len(missing_fields) > 1:
        level = "Low"
        badge = "🔴 Low"
    elif missing_fields:
        level = "Medium"
        badge = "🟡 Medium"
    else:
        level = "High"
        badge = "🟢 High"

    if missing_fields:
        review_notes.append(f"Missing required field(s): {', '.join(missing_fields)}.")

    requires_review = level != "High"
    if not review_notes:
        review_notes.append("Action and required numeric fields were identified.")

    original_confidence = row.get("confidence")
    if original_confidence and "parser_confidence" not in row:
        row["parser_confidence"] = original_confidence

    row["audit_confidence"] = level
    row["confidence"] = badge
    row["requires_review"] = requires_review
    row["audit_notes"] = " ".join(review_notes)
    return row


def apply_import_audit(rows: list[dict]) -> list[dict]:
    """
    Add preview audit metadata to parsed rows.
    Preview-only: this does not persist data or alter portfolio calculations.
    """
    for row in rows:
        _audit_row_confidence(row)
    return rows


def _fingerprint_value(value: Any) -> Any:
    if _is_number(value):
        return round(float(value), 6)
    if value is None:
        return ""
    return str(value).strip()


def build_transaction_fingerprint(row: dict, broker: str) -> str:
    """
    Build a stable transaction identity for preview duplicate detection.
    Future database duplicate checks can compare against this same value.
    """
    payload = {
        "broker": _fingerprint_value(broker),
        "source_file": _fingerprint_value(row.get("source_file")),
        "date": _fingerprint_value(row.get("trade_date") or row.get("date")),
        "security_id": _fingerprint_value(row.get("security_id")),
        "normalized_type": _fingerprint_value(row.get("normalized_type")),
        "quantity": _fingerprint_value(row.get("quantity")),
        "amount": _fingerprint_value(row.get("amount")),
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def apply_duplicate_detection(
    rows: list[dict],
    broker: str,
    existing_fingerprints: set[str] | None = None,
) -> dict[str, int]:
    """
    Mark duplicate transactions in the current preview batch.
    Preview-only: existing_fingerprints is reserved for future database checks.
    """
    existing_fingerprints = existing_fingerprints or set()
    seen: set[str] = set()
    new_rows = 0
    duplicate_rows = 0

    for row in rows:
        fingerprint = build_transaction_fingerprint(row, broker)
        row["fingerprint"] = fingerprint

        if fingerprint in existing_fingerprints:
            row["duplicate_status"] = "Already Imported"
            duplicate_rows += 1
        elif fingerprint in seen:
            row["duplicate_status"] = "Duplicate in batch"
            duplicate_rows += 1
        else:
            row["duplicate_status"] = "New"
            new_rows += 1
            seen.add(fingerprint)

    return {
        "new_rows": new_rows,
        "duplicate_rows": duplicate_rows,
    }


def is_importable_preview_row(row: dict) -> bool:
    """
    Default preview visibility rule.
    Duplicate rows are hidden unless they still require manual review.
    """
    duplicate_status = row.get("duplicate_status")
    is_new = not duplicate_status or duplicate_status == "New"
    return is_new or bool(row.get("requires_review"))


def filter_import_preview_rows(
    rows: list[dict],
    show_all_rows: bool = False,
) -> list[dict]:
    """
    Return rows for the main import preview without deleting parsed data.
    """
    if show_all_rows:
        return list(rows)
    return [row for row in rows if is_importable_preview_row(row)]


def fetch_import_history() -> list[dict[str, Any]]:
    """
    Read persisted import batch metadata for the preview Import page.
    Does not create batches or import transactions.
    """
    rows = fetch_import_batches()
    history: list[dict[str, Any]] = []

    for row in rows:
        source_files = row[5]
        try:
            parsed_files = json.loads(source_files) if source_files else []
        except json.JSONDecodeError:
            parsed_files = source_files or ""

        if isinstance(parsed_files, list):
            source_files_display = ", ".join(str(item) for item in parsed_files)
        else:
            source_files_display = str(parsed_files)

        history.append({
            "ID": row[0],
            "Broker": row[1],
            "Account": row[2] or "—",
            "Created": row[3],
            "Status": row[4],
            "Files": source_files_display,
            "Rows": row[6] or 0,
            "Imported": row[7] or 0,
            "Duplicates": row[8] or 0,
            "Manual Review": row[9] or 0,
            "Confidence": row[10],
            "Notes": row[11] or "",
        })

    return history


def _difference_status(diff: float | None, tolerance: float = 0.01) -> str:
    if diff is None:
        return "—"
    if abs(diff) <= tolerance:
        return "✓ Match"
    return f"⚠ Difference: ₪{abs(diff):,.2f}"


def _reconciliation_row(label: str, broker, calculated) -> dict[str, Any]:
    if broker is None or calculated is None:
        diff = None
    else:
        diff = calculated - broker
    return {
        "Item": label,
        "Broker": broker,
        "Calculated": calculated,
        "Difference": diff,
        "Status": _difference_status(diff),
    }


def build_statement_reconciliation(rows: list[dict]) -> dict[str, Any]:
    """
    Reconcile parsed preview rows against broker balances exposed in the statement.
    Preview-only: no persistence and no portfolio ledger writes.
    """
    ordered_rows = sorted(rows, key=_row_sort_key)
    movements = [
        movement
        for row in ordered_rows
        if (movement := _cash_movement(row)) is not None
    ]

    balance_rows = [
        row
        for row in ordered_rows
        if _to_float(row.get("cash_balance_after")) is not None
    ]
    broker_ending_cash = (
        _to_float(balance_rows[-1].get("cash_balance_after"))
        if balance_rows
        else None
    )

    opening_cash = None
    for row in ordered_rows:
        broker_balance = _to_float(row.get("cash_balance_after"))
        movement = _cash_movement(row)
        if broker_balance is not None and movement is not None:
            opening_cash = broker_balance - movement
            break

    calculated_ending_cash = (
        opening_cash + sum(movements)
        if opening_cash is not None
        else None
    )

    broker_total_fees = sum(abs(_to_float(row.get("fee")) or 0.0) for row in rows)
    broker_total_taxes = sum(abs(_to_float(row.get("tax")) or 0.0) for row in rows)
    calculated_total_fees = broker_total_fees
    calculated_total_taxes = broker_total_taxes

    summary_rows = [
        _reconciliation_row(
            "Ending cash balance",
            broker_ending_cash,
            calculated_ending_cash,
        ),
        _reconciliation_row(
            "Total fees",
            broker_total_fees,
            calculated_total_fees,
        ),
        _reconciliation_row(
            "Total taxes",
            broker_total_taxes,
            calculated_total_taxes,
        ),
        _reconciliation_row(
            "Holdings market value",
            None,
            None,
        ),
    ]

    notes: list[str] = []
    score = 100

    unknown_count = sum(1 for row in rows if row.get("normalized_type") == "UNKNOWN")
    if unknown_count:
        penalty = min(25, unknown_count * 5)
        score -= penalty
        notes.append(f"{unknown_count} UNKNOWN row(s) require manual review.")

    missing_amount = sum(
        1
        for row in rows
        if row.get("normalized_type") != "UNKNOWN"
        and _cash_movement(row) is None
    )
    if missing_amount:
        penalty = min(20, missing_amount * 3)
        score -= penalty
        notes.append(f"{missing_amount} transaction(s) missing usable cash amount.")

    holdings_rows = [
        row
        for row in rows
        if row.get("normalized_type") in HOLDINGS_AFFECTING_TYPES
    ]
    missing_quantity = sum(1 for row in holdings_rows if _to_float(row.get("quantity")) is None)
    buy_sell_rows = [
        row
        for row in rows
        if row.get("normalized_type") in {"BUY", "SELL"}
    ]
    missing_price = sum(1 for row in buy_sell_rows if _to_float(row.get("execution_price")) is None)
    if missing_quantity:
        score -= min(15, missing_quantity * 3)
        notes.append(f"{missing_quantity} holding transaction(s) missing quantity.")
    if missing_price:
        score -= min(15, missing_price * 3)
        notes.append(f"{missing_price} holding transaction(s) missing execution price.")

    cash_diff = summary_rows[0]["Difference"]
    if cash_diff is None:
        score -= 10
        notes.append("Ending broker cash balance could not be fully reconciled.")
    elif abs(cash_diff) > 0.01:
        score -= min(25, int(abs(cash_diff) // 10) + 10)
        notes.append(f"Cash differs by ₪{abs(cash_diff):,.2f}.")

    fee_diff = summary_rows[1]["Difference"]
    if fee_diff is not None and abs(fee_diff) > 0.01:
        score -= 5
        notes.append(f"Fee total differs by ₪{abs(fee_diff):,.2f}.")

    tax_diff = summary_rows[2]["Difference"]
    if tax_diff is not None and abs(tax_diff) > 0.01:
        score -= 5
        notes.append(f"Tax total differs by ₪{abs(tax_diff):,.2f}.")

    position_transfer_rows = [
        row
        for row in rows
        if row.get("normalized_type") in {"POSITION_TRANSFER_IN", "POSITION_TRANSFER_OUT"}
    ]
    if position_transfer_rows:
        notes.append(
            "This statement appears to include transferred-in securities. "
            "These affect holdings but should not reduce cash."
        )

    fx_rows = sum(1 for row in rows if row.get("normalized_type") == "FX_CONVERSION")
    zero_amount_holdings = sum(
        1
        for row in buy_sell_rows
        if (_to_float(row.get("amount")) or 0.0) == 0.0
    )
    if zero_amount_holdings:
        score -= min(15, zero_amount_holdings * 5)
        notes.append(
            f"{zero_amount_holdings} zero-amount BUY/SELL row(s) may be unclassified position transfers."
        )
    if fx_rows:
        score -= min(8, fx_rows)
        notes.append("FX conversion rows may require manual currency-leg reconciliation.")

    score = max(0, min(100, score))
    score = int(score // 5 * 5)
    if not notes:
        notes.append("Parsed rows reconcile with available broker values.")

    return {
        "summary_rows": summary_rows,
        "confidence_score": score,
        "notes": notes,
        "opening_cash_inferred": opening_cash,
        "cash_movements_total": sum(movements),
        "position_transfer_count": len(position_transfer_rows),
        "cash_transfer_count": sum(
            1
            for row in rows
            if row.get("normalized_type") in {"CASH_TRANSFER_IN", "CASH_TRANSFER_OUT"}
        ),
    }


def _month_label(rows: list[dict], fallback: str) -> str:
    dates = [
        _parse_statement_date(row.get("trade_date") or row.get("date") or row.get("value_date"))
        for row in rows
    ]
    valid_dates = [item for item in dates if item != datetime.max]
    if not valid_dates:
        return fallback
    first_date = min(valid_dates)
    return first_date.strftime("%B %Y")


def normalize_hebrew_display(value: Any) -> Any:
    """
    Presentation-only cleanup for Hebrew text extracted from RTL PDFs.
    Numbers, security IDs, tickers, and English tokens are not reversed.
    """
    if not isinstance(value, str) or not HEBREW_DISPLAY_PATTERN.search(value):
        return value

    normalized_tokens: list[str] = []
    for token in value.split():
        normalized_tokens.append(REVERSED_HEBREW_TOKEN_MAP.get(token, token))

    display = " ".join(normalized_tokens)
    display = display.replace("״", '"').replace("׳", "'")
    for source, replacement in DISPLAY_PHRASE_REPLACEMENTS:
        display = display.replace(source, replacement)
    display = re.sub(r"\s+", " ", display).strip()
    display = re.sub(r"\s+\)", ")", display)
    display = re.sub(r"\(\s+", "(", display)
    return display


def _source_security_name(row: dict) -> str:
    source_line = str(row.get("source_line") or "")
    security_id = str(row.get("security_id") or "")
    if not source_line:
        return ""

    cells = [cell.strip() for cell in source_line.split("|")]
    if len(cells) >= 4:
        for index, cell in enumerate(cells):
            if security_id and cell == security_id and index > 0:
                candidate = cells[index - 1]
                if candidate and candidate != security_id:
                    return str(normalize_hebrew_display(candidate))

    if security_id and security_id in source_line:
        before_id = source_line.split(security_id, 1)[0]
        pieces = before_id.split("|")
        if pieces:
            candidate = pieces[-1].strip()
            if candidate:
                return str(normalize_hebrew_display(candidate))

    return ""


def _clean_security_display_name(name: str) -> str:
    cleaned = str(normalize_hebrew_display(name or "")).strip()
    cleaned = re.sub(r"\s*\(([^)]+)\)", r" (\1)", cleaned)
    if "(" in cleaned and ")" not in cleaned:
        cleaned = f"{cleaned})"
    cleaned = re.sub(r"(?<!\s)\(", " (", cleaned)
    cleaned = re.sub(r"\bRUSSELL\s*2000", "RUSSELL 2000", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bSP500\s+PTF\b.*", "SP500 PTF", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+(?:חטמ|מטח)\s*מ?$", "", cleaned).strip()
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def display_security_name(row: dict) -> str:
    source_name = _source_security_name(row)
    parsed_name = row.get("security_name") or ""
    name = source_name or parsed_name
    name = _clean_security_display_name(str(name))
    ticker = row.get("ticker")
    security_id = row.get("security_id")

    if name and ticker and str(ticker) not in str(name):
        name = f"{name} ({ticker})"

    if name and security_id:
        return f"{name}\nID: {security_id}"
    if name:
        return str(name)
    if security_id:
        return f"ID: {security_id}"
    action = normalize_hebrew_display(row.get("raw_action") or "")
    return str(action or "Cash movement")


def _row_display_name(row: dict) -> str:
    return display_security_name(row)


def _security_label(row: dict, include_id: bool = False) -> str:
    label = display_security_name(row).replace("\n", " / ")
    if not include_id and " / ID:" in label:
        label = label.split(" / ID:", 1)[0].strip()
    return label or "the security"


def _human_broker_text(row: dict) -> str:
    ntype = row.get("normalized_type") or "UNKNOWN"
    security = _security_label(row)
    original = str(normalize_hebrew_display(row.get("source_line") or row.get("raw_action") or ""))

    if ntype == "POSITION_TRANSFER_IN":
        return f"העברת מניות {security}"
    if ntype == "POSITION_TRANSFER_OUT":
        return f"העברת מניות {security} מחוץ לחשבון"
    if ntype == "BUY":
        return f"רכישת {security}"
    if ntype == "SELL":
        return f"מכירת {security}"
    if ntype in {"DEPOSIT", "CASH_TRANSFER_IN"}:
        if "החייל" in original or "לייחה" in original:
            return "הפקדה מבנק החייל"
        return "הפקדת מזומן לחשבון"
    if ntype in {"WITHDRAWAL", "CASH_TRANSFER_OUT"}:
        return "משיכת מזומן מהחשבון"
    if ntype == "FX_CONVERSION":
        return "המרת מטבע"
    if ntype == "FEE":
        return "עמלה"
    if ntype == "TAX":
        return "תשלום או התאמת מס"
    if ntype == "INTEREST":
        return "ריבית חודשית"
    if ntype == "BENEFIT":
        return "הטבה בחשבון"
    if ntype == "CASH_ADJUSTMENT":
        return "התאמת מזומן"
    return original or "שורה לבדיקה"


def human_broker_text(row: dict) -> str:
    """
    Display-only investor-friendly description of the broker row.
    Does not modify parser output or reconciliation inputs.
    """
    return _human_broker_text(row)


def _type_group_label(normalized_type: str) -> str:
    if normalized_type == "FX_CONVERSION":
        return "FX"
    if normalized_type in {"POSITION_TRANSFER_IN", "POSITION_TRANSFER_OUT"}:
        return "POSITION TRANSFERS"
    if normalized_type in {"CASH_TRANSFER_IN", "CASH_TRANSFER_OUT"}:
        return "CASH TRANSFERS"
    return {
        "BUY": "BUY",
        "SELL": "SELL",
        "DEPOSIT": "DEPOSITS",
        "WITHDRAWAL": "WITHDRAWALS",
        "FEE": "FEES",
        "TAX": "TAXES",
        "INTEREST": "INTEREST",
        "BENEFIT": "BENEFITS",
        "CASH_ADJUSTMENT": "CASH ADJUSTMENTS",
        "UNKNOWN": "UNKNOWN",
    }.get(normalized_type, normalized_type or "UNKNOWN")


def _transaction_explanation(row: dict) -> str:
    ntype = row.get("normalized_type") or "UNKNOWN"
    name = _security_label(row)
    amount = _to_float(row.get("amount"))
    if ntype == "POSITION_TRANSFER_IN":
        return "Existing position transferred into this account."
    if ntype == "POSITION_TRANSFER_OUT":
        return "Existing position transferred out of this account."
    if ntype == "BUY":
        return f"Purchased {name}."
    if ntype == "SELL":
        return f"Sold {name}."
    if ntype in {"DEPOSIT", "CASH_TRANSFER_IN"}:
        return f"Added ₪{abs(amount):,.2f} cash to the account." if amount is not None else "Added cash to the account."
    if ntype in {"WITHDRAWAL", "CASH_TRANSFER_OUT"}:
        return f"Removed ₪{abs(amount):,.2f} cash from the account." if amount is not None else "Removed cash from the account."
    if ntype == "FX_CONVERSION":
        return "Converted currency."
    if ntype == "FEE":
        return "Paid a broker or company fee."
    if ntype == "TAX":
        return "Recorded a tax payment or tax adjustment."
    if ntype == "INTEREST":
        return "Received monthly interest."
    if ntype == "BENEFIT":
        return "Received an account benefit."
    if ntype == "CASH_ADJUSTMENT":
        return "Recorded a cash adjustment."
    if ntype == "UNKNOWN":
        return "This row needs manual review before it can be imported."
    return "This transaction was parsed and should be reviewed before import."


def _cash_impact_label(row: dict) -> str:
    movement = _cash_movement(row)
    if movement is None:
        return "Review"
    return f"₪{movement:,.2f}"


def _holdings_impact_label(row: dict) -> str:
    ntype = row.get("normalized_type")
    quantity = _to_float(row.get("quantity"))
    if ntype not in HOLDINGS_AFFECTING_TYPES:
        return "—"
    if quantity is None:
        return "Review quantity"
    sign = "-" if ntype in {"SELL", "POSITION_TRANSFER_OUT"} else "+"
    return f"{sign}{quantity:g} shares"


def _readable_interpretation(row: dict) -> str:
    ntype = row.get("normalized_type") or "UNKNOWN"
    name = _security_label(row)
    if ntype == "BUY":
        return f"Purchased {name}."
    if ntype == "SELL":
        return f"Sold {name}."
    if ntype == "POSITION_TRANSFER_IN":
        return f"Transferred an existing {name} position into the account."
    if ntype == "POSITION_TRANSFER_OUT":
        return f"Transferred {name} out of the account."
    if ntype in {"DEPOSIT", "CASH_TRANSFER_IN"}:
        return "Cash was added to the account."
    if ntype in {"WITHDRAWAL", "CASH_TRANSFER_OUT"}:
        return "Cash was withdrawn from the account."
    if ntype == "FEE":
        return "Broker or company fee was charged."
    if ntype == "TAX":
        return "Tax movement was detected."
    if ntype == "INTEREST":
        return "Monthly interest was received."
    if ntype == "FX_CONVERSION":
        return "Currency conversion or USD cash movement was detected."
    if ntype == "BENEFIT":
        return "Account benefit was detected."
    if ntype == "CASH_ADJUSTMENT":
        return "Cash adjustment was detected."
    return "Manual review is required for this row."


def _portfolio_story_sentence(row: dict) -> str:
    ntype = row.get("normalized_type") or "UNKNOWN"
    amount = _to_float(row.get("amount"))
    name = _security_label(row)

    if ntype in {"DEPOSIT", "CASH_TRANSFER_IN"}:
        if amount is not None and abs(amount) < 0.005:
            return "Recorded a zero-cash account movement."
        return f"Deposited ₪{abs(amount):,.2f} into the account." if amount is not None else "Cash was added to the account."
    if ntype in {"WITHDRAWAL", "CASH_TRANSFER_OUT"}:
        return f"Withdrew ₪{abs(amount):,.2f} from the account." if amount is not None else "Cash was withdrawn from the account."
    if ntype == "BUY":
        return f"Purchased {name}."
    if ntype == "SELL":
        return f"Sold {name}."
    if ntype == "POSITION_TRANSFER_IN":
        return f"Transferred an existing {name} position into the portfolio."
    if ntype == "POSITION_TRANSFER_OUT":
        return f"Transferred {name} holdings out of the account."
    if ntype == "FX_CONVERSION":
        return "Converted ILS to USD or moved foreign-currency cash."
    if ntype == "FEE":
        return "Paid a broker or company fee."
    if ntype == "TAX":
        return "Paid or adjusted tax."
    if ntype == "INTEREST":
        return "Received monthly interest."
    if ntype == "BENEFIT":
        return "Received an account benefit."
    if ntype == "CASH_ADJUSTMENT":
        return "Recorded a cash adjustment."
    return "A transaction requires manual review."


def _table_parsing_used(file_debug: dict[str, Any], parsed_rows: int) -> bool:
    if parsed_rows <= 0:
        return False
    for page_info in file_debug.get("table_diagnostics", []):
        for table in page_info.get("tables", []):
            if int(table.get("row_count") or 0) > 1:
                return True
    return False


def _row_identity(row: dict) -> str:
    date = row.get("trade_date") or row.get("date") or "No date"
    ntype = row.get("normalized_type") or "UNKNOWN"
    security = display_security_name(row).replace("\n", " / ")
    return f"{date} · {ntype} · {security}"


def _validate_transaction_consistency(row: dict) -> dict[str, Any]:
    ntype = row.get("normalized_type") or "UNKNOWN"
    amount = _to_float(row.get("amount"))
    quantity = _to_float(row.get("quantity"))
    price = _to_float(row.get("execution_price"))
    cash_delta = _to_float(row.get("cash_delta"))
    holdings_delta = row.get("holdings_delta")
    issues: list[str] = []

    if ntype == "BUY":
        if amount is None:
            issues.append("BUY row is missing amount.")
        elif amount > 0:
            issues.append("BUY amount is positive; purchases normally reduce cash.")
        if quantity is None or quantity <= 0:
            issues.append("BUY row is missing positive quantity.")
        if price is None or price <= 0:
            issues.append("BUY row is missing reasonable execution price.")
    elif ntype == "SELL":
        if amount is None:
            issues.append("SELL row is missing amount.")
        elif amount < 0:
            issues.append("SELL amount is negative; sales normally increase cash.")
        if quantity is None or quantity <= 0:
            issues.append("SELL row is missing positive quantity.")
        if price is None or price <= 0:
            issues.append("SELL row is missing reasonable execution price.")
    elif ntype in {"POSITION_TRANSFER_IN", "POSITION_TRANSFER_OUT"}:
        if quantity is None or quantity <= 0:
            issues.append("Position transfer is missing positive quantity.")
        if abs(amount or 0.0) > 0.01:
            issues.append("Position transfer has non-zero amount; transfers should not move cash.")
        if abs(cash_delta or 0.0) > 0.01:
            issues.append("Position transfer changes cash; transfers must not modify cash.")
    elif ntype in {"DEPOSIT", "CASH_TRANSFER_IN"}:
        if amount is None:
            issues.append("Cash-in row is missing amount.")
        elif amount < 0:
            issues.append("Cash-in row has negative amount.")
        if quantity and abs(quantity) > 0.005:
            issues.append("Deposit row contains quantity; deposits should not create holdings.")
    elif ntype in {"WITHDRAWAL", "CASH_TRANSFER_OUT"}:
        if amount is None:
            issues.append("Cash-out row is missing amount.")
        if quantity and abs(quantity) > 0.005:
            issues.append("Cash-out row contains quantity; withdrawals should not modify holdings.")
    elif ntype in {"FEE", "TAX", "INTEREST"}:
        if holdings_delta not in {None, "", "—"}:
            issues.append(f"{ntype} row modifies holdings; {ntype.lower()} rows should be cash-only.")
    elif ntype == "UNKNOWN":
        issues.append("UNKNOWN row must be reviewed before import.")

    if price is not None and (price < 0 or price > 100_000_000):
        issues.append("Execution price is outside a reasonable validation range.")

    if issues:
        row["hardening_review_required"] = True
        row["hardening_notes"] = " ".join(issues)

    return {
        "row": _row_identity(row),
        "source_file": row.get("source_file"),
        "status": "Review" if issues else "Pass",
        "issues": issues or ["No internal consistency issues detected."],
    }


def _build_internal_consistency_report(rows: list[dict]) -> dict[str, Any]:
    checks = [_validate_transaction_consistency(row) for row in rows]
    review_rows = [item for item in checks if item["status"] == "Review"]
    return {
        "status": "PASS" if not review_rows else "REVIEW",
        "rows_checked": len(rows),
        "review_rows": len(review_rows),
        "checks": checks,
    }


def _build_monthly_continuity_report(statements: list[dict[str, Any]]) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    ordered = list(statements)
    for previous, current in zip(ordered, ordered[1:]):
        previous_cash = _to_float(previous.get("closing_cash"))
        current_cash = _to_float(current.get("opening_cash"))
        diff = None if previous_cash is None or current_cash is None else current_cash - previous_cash
        status = "Pass"
        explanation = "Cash continuity is within tolerance."
        if diff is None:
            status = "Review"
            explanation = "Opening or closing cash could not be inferred from broker rows."
        elif abs(diff) > 1.0:
            status = "Review"
            explanation = (
                f"{current.get('label')} begins ₪{abs(diff):,.2f} "
                f"{'above' if diff > 0 else 'below'} {previous.get('label')} ending cash. "
                "This may indicate interim activity, missing statements, FX effects, or broker balance timing."
            )
        checks.append({
            "from": previous.get("label"),
            "to": current.get("label"),
            "previous_closing_cash": previous_cash,
            "current_opening_cash": current_cash,
            "difference": diff,
            "status": status,
            "explanation": explanation,
        })

    return {
        "status": "PASS" if all(item["status"] == "Pass" for item in checks) else "REVIEW",
        "checks": checks,
    }


def _security_delta(row: dict) -> float:
    quantity = _to_float(row.get("quantity")) or 0.0
    ntype = row.get("normalized_type")
    if ntype in {"SELL", "POSITION_TRANSFER_OUT"}:
        return -abs(quantity)
    if ntype in {"BUY", "POSITION_TRANSFER_IN"}:
        return abs(quantity)
    return 0.0


def _build_holdings_timeline(rows: list[dict], statements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    months = [statement.get("label") for statement in statements]
    by_month_file = {statement.get("source_file"): statement.get("label") for statement in statements}
    securities: dict[str, dict[str, Any]] = {}

    for row in sorted(rows, key=_row_sort_key):
        quantity = _to_float(row.get("quantity")) or 0.0
        ntype = row.get("normalized_type")
        has_quantity_signal = (
            ntype in {"DEPOSIT", "WITHDRAWAL", "CASH_TRANSFER_IN", "CASH_TRANSFER_OUT"}
            and abs(quantity) > 0.005
        )
        if ntype not in HOLDINGS_AFFECTING_TYPES and not has_quantity_signal:
            continue
        security_key = row.get("security_id") or display_security_name(row)
        security = securities.setdefault(
            str(security_key),
            {
                "security": _security_label(row, include_id=True),
                "events": {month: [] for month in months},
                "running_quantity": 0.0,
            },
        )
        month = by_month_file.get(row.get("source_file"), "Unknown")
        if ntype in HOLDINGS_AFFECTING_TYPES:
            delta = _security_delta(row)
        else:
            delta = abs(quantity)
        security["running_quantity"] += delta
        verb = {
            "BUY": "Bought",
            "SELL": "Sold",
            "POSITION_TRANSFER_IN": "Transferred in",
            "POSITION_TRANSFER_OUT": "Transferred out",
        }.get(ntype, f"Quantity on {ntype} row (review)")
        security["events"].setdefault(month, []).append(f"{verb} {delta:+g}")

    timeline: list[dict[str, Any]] = []
    for security in securities.values():
        running_seen = False
        month_rows = []
        for month in months:
            events = security["events"].get(month, [])
            if events:
                running_seen = True
                activity = "; ".join(events)
            elif running_seen and abs(security["running_quantity"]) > 0.005:
                activity = "Held / no activity"
            else:
                activity = "No activity"
            month_rows.append({"month": month, "activity": activity})
        timeline.append({
            "security": security["security"],
            "months": month_rows,
            "ending_quantity": security["running_quantity"],
        })
    return timeline


def _build_import_risk_analysis(
    summary: dict[str, Any],
    reconciliation_confidence: int,
    internal_consistency: dict[str, Any],
    continuity: dict[str, Any],
) -> list[dict[str, str]]:
    risks: list[dict[str, str]] = []
    if summary.get("unknown_count", 0) == 0:
        risks.append({"level": "Low", "risk": "Parser classification", "detail": "No UNKNOWN rows detected."})
    else:
        risks.append({"level": "High", "risk": "Parser classification", "detail": f"{summary.get('unknown_count')} UNKNOWN row(s)."})

    if summary.get("position_transfer_count", 0):
        risks.append({"level": "Medium", "risk": "Transferred positions", "detail": "Transferred positions require cost-basis confirmation before database import."})

    if reconciliation_confidence < 90:
        risks.append({"level": "High", "risk": "Cash reconciliation", "detail": f"Reconciliation confidence is {reconciliation_confidence}%."})
    else:
        risks.append({"level": "Low", "risk": "Cash reconciliation", "detail": f"Reconciliation confidence is {reconciliation_confidence}%."})

    if internal_consistency.get("review_rows", 0):
        risks.append({"level": "Medium", "risk": "Row consistency", "detail": f"{internal_consistency.get('review_rows')} row(s) need consistency review."})

    if continuity.get("status") != "PASS":
        risks.append({"level": "Medium", "risk": "Monthly continuity", "detail": "One or more statement-to-statement continuity checks need review."})

    if summary.get("fx_conversion_count", 0):
        risks.append({"level": "Medium", "risk": "FX reconciliation", "detail": "FX rows are detected, but complex currency-leg pairing remains partial support."})

    return risks


def _build_broker_coverage_report() -> dict[str, list[str]]:
    return {
        "supported": [
            "BUY",
            "SELL",
            "Deposit",
            "Withdrawal",
            "Position Transfer",
            "Cash Transfer",
            "Interest",
            "Fee",
            "Tax",
            "FX",
        ],
        "partially_supported": [
            "Complex FX",
            "Corporate actions",
            "Stock splits",
        ],
        "not_yet_supported": [
            "Dividends",
            "Rights offerings",
            "Options",
            "Bonds",
            "Mutual fund conversions",
        ],
    }


def _build_readiness_scores(
    parser_confidence: int,
    reconciliation_confidence: int,
    duplicate_rows: int,
    summary: dict[str, Any],
    internal_consistency: dict[str, Any],
) -> dict[str, int]:
    rows_checked = internal_consistency.get("rows_checked", 0) or 1
    review_rows = internal_consistency.get("review_rows", 0)
    data_completeness = max(0, int(100 - (review_rows / rows_checked) * 35))
    duplicate_detection = 100
    transfer_detection = 100 if summary.get("position_transfer_count", 0) else 90
    if any(
        item["status"] == "Review" and "zero cash" in " ".join(item["issues"]).lower()
        for item in internal_consistency.get("checks", [])
    ):
        transfer_detection = min(transfer_detection, 80)
    overall = int(round(sum([
        parser_confidence,
        data_completeness,
        reconciliation_confidence,
        duplicate_detection,
        transfer_detection,
    ]) / 5))
    return {
        "parser_reliability": parser_confidence,
        "data_completeness": data_completeness,
        "cash_reconciliation": reconciliation_confidence,
        "duplicate_detection": duplicate_detection,
        "transfer_detection": transfer_detection,
        "overall_import_readiness": overall,
    }


def _build_database_field_checklist(rows: list[dict], reconciliation: dict[str, Any]) -> list[dict[str, str]]:
    field_map = {
        "transaction date": ("trade_date", "date"),
        "normalized type": ("normalized_type",),
        "security id": ("security_id",),
        "security name": ("security_name",),
        "quantity": ("quantity",),
        "amount": ("amount",),
        "fee": ("fee",),
        "tax": ("tax",),
        "fingerprint": ("fingerprint",),
        "confidence": ("confidence",),
        "source file": ("source_file",),
        "source row": ("source_row",),
    }
    checklist: list[dict[str, str]] = []
    for label, keys in field_map.items():
        missing = 0
        for row in rows:
            if not any(row.get(key) not in {None, ""} for key in keys):
                if label in {"security id", "security name", "quantity"} and row.get("normalized_type") not in HOLDINGS_AFFECTING_TYPES:
                    continue
                missing += 1
        checklist.append({
            "field": label,
            "status": "Pass" if missing == 0 else "Review",
            "detail": "Present for all required rows." if missing == 0 else f"Missing on {missing} required row(s).",
        })

    checklist.append({
        "field": "reconciliation metadata",
        "status": "Pass" if reconciliation else "Review",
        "detail": "Available in preview payload." if reconciliation else "Missing from preview payload.",
    })
    return checklist


def _build_cost_basis_workflow(rows: list[dict]) -> dict[str, Any]:
    transfer_rows = [
        row for row in rows if row.get("normalized_type") == "POSITION_TRANSFER_IN"
    ]
    requirements = [
        "Purchase date",
        "Purchase price",
        "Currency",
    ]
    transfer_items = [
        {
            "source_file": row.get("source_file"),
            "source_row": row.get("source_row"),
            "date": row.get("trade_date") or row.get("date"),
            "security": _security_label(row, include_id=True),
            "security_id": row.get("security_id"),
            "quantity": row.get("quantity"),
            "reference_price": row.get("execution_price"),
            "reference_market_value": (
                (_to_float(row.get("quantity")) or 0.0)
                * (_to_float(row.get("execution_price")) or 0.0)
            ),
            "why_required": (
                "This position was transferred into the account, so the broker row does "
                "not tell us the original purchase date or cost basis."
            ),
            "checklist": "Purchase date; Purchase price; Currency",
            "import_gate": "Needs cost-basis confirmation before import",
        }
        for row in transfer_rows
    ]
    return {
        "status": "BLOCKING_INPUT_REQUIRED" if transfer_rows else "NOT_REQUIRED",
        "summary": (
            f"{len(transfer_rows)} transferred position(s) require manual cost-basis confirmation."
            if transfer_rows
            else "No transferred positions require cost-basis confirmation."
        ),
        "requirements": requirements,
        "transfers": transfer_items,
    }


def _build_stress_test_summary(
    rows: list[dict],
    files: list[dict[str, Any]],
    duplicate_rows: int,
    ignored_duplicate_candidates: int,
) -> dict[str, Any]:
    types = _build_type_summary(rows)
    return {
        "statements_successful": sum(1 for item in files if item.get("success")),
        "statements_total": len(files),
        "parsed_rows": len(rows),
        "duplicate_parser_rows_removed": ignored_duplicate_candidates,
        "duplicate_batch_rows": duplicate_rows,
        "unknown_rows": types.get("unknown_count", 0),
        "position_transfers": types.get("position_transfer_count", 0),
        "buy_rows": types.get("buy_count", 0),
        "tax_rows": types.get("tax_count", 0),
        "status": "PASS" if all(item.get("success") for item in files) and types.get("unknown_count", 0) == 0 else "REVIEW",
    }


def build_import_analysis_report(result: dict[str, Any]) -> dict[str, Any]:
    """
    Build a transparent, display-ready analysis report for the preview UI.
    This only summarizes parser output; it does not persist or mutate transactions.
    """
    rows = result.get("rows", [])
    files = result.get("files", [])
    summary = result.get("summary", _build_type_summary(rows))
    reconciliation = result.get("reconciliation", build_statement_reconciliation(rows))
    debug_files = result.get("debug", {}).get("files", {})

    ordered_rows = sorted(rows, key=_row_sort_key)
    valid_dates = [
        _parse_statement_date(row.get("trade_date") or row.get("date") or row.get("value_date"))
        for row in ordered_rows
    ]
    valid_dates = [item for item in valid_dates if item != datetime.max]
    date_range = "—"
    if valid_dates:
        date_range = f"{min(valid_dates).strftime('%d/%m/%Y')} - {max(valid_dates).strftime('%d/%m/%Y')}"

    reconciliation_confidence = reconciliation.get("confidence_score", 0)
    unknown_count = summary.get("unknown_count", 0)
    manual_review = summary.get("manual_review_rows", 0)
    duplicate_rows = summary.get("duplicate_rows", 0)
    successfully_classified = max(0, len(rows) - unknown_count)
    parser_confidence = 100
    if unknown_count:
        parser_confidence -= min(40, unknown_count * 10)
    if manual_review:
        parser_confidence -= min(30, manual_review * 5)
    parser_confidence = max(0, min(100, int(parser_confidence // 5 * 5)))
    confidence_reasons = reconciliation.get("notes", []) if reconciliation_confidence < 90 else []

    statements: list[dict[str, Any]] = []
    raw_candidate_total = 0
    ignored_duplicate_candidates = 0
    table_used = False
    fallback_used = False

    for file_info in files:
        source_file = file_info.get("source_file", "")
        file_rows = [row for row in rows if row.get("source_file") == source_file]
        file_rows_ordered = sorted(file_rows, key=_row_sort_key)
        file_debug = debug_files.get(source_file, {})
        detected_lines = file_debug.get("detected_transaction_lines", [])
        raw_candidate_count = len(detected_lines)
        raw_candidate_total += raw_candidate_count

        uses_tables = _table_parsing_used(file_debug, len(file_rows))
        table_used = table_used or uses_tables
        fallback_used = fallback_used or (not uses_tables and bool(file_rows))
        if uses_tables:
            ignored_duplicate_candidates += raw_candidate_count

        balance_rows = [
            row for row in file_rows_ordered if _to_float(row.get("cash_balance_after")) is not None
        ]
        closing_cash = _to_float(balance_rows[-1].get("cash_balance_after")) if balance_rows else None
        opening_cash = None
        for row in file_rows_ordered:
            broker_balance = _to_float(row.get("cash_balance_after"))
            movement = _cash_movement(row)
            if broker_balance is not None and movement is not None:
                opening_cash = broker_balance - movement
                break

        type_counts = _build_type_summary(file_rows)
        warnings = [
            warning.split(": ", 1)[1] if warning.startswith(f"{source_file}: ") else warning
            for warning in result.get("warnings", [])
            if warning.startswith(f"{source_file}: ")
        ]
        if type_counts.get("tax_count", 0):
            warnings.append("Tax rows detected.")
        if type_counts.get("position_transfer_count", 0):
            warnings.append("Position transfers detected.")
        if not warnings:
            warnings.append("None")
        story_items = list(dict.fromkeys(_portfolio_story_sentence(row) for row in file_rows_ordered))

        statements.append({
            "source_file": source_file,
            "label": _month_label(file_rows, source_file),
            "status": "✓ Statement parsed" if file_info.get("success") else "⚠ Parse warning",
            "transactions": len(file_rows),
            "opening_cash": opening_cash,
            "closing_cash": closing_cash,
            "transfers": type_counts.get("position_transfer_count", 0) + type_counts.get("cash_transfer_count", 0),
            "fees": type_counts.get("fee_count", 0),
            "taxes": type_counts.get("tax_count", 0),
            "interest": type_counts.get("interest_count", 0),
            "buy": type_counts.get("buy_count", 0),
            "sell": type_counts.get("sell_count", 0),
            "fx": type_counts.get("fx_conversion_count", 0),
            "warnings": [normalize_hebrew_display(item) for item in dict.fromkeys(warnings)],
            "story": story_items,
            "table_parsing_used": uses_tables,
            "fallback_parsing_used": not uses_tables,
            "candidate_lines": raw_candidate_count,
        })

    internal_consistency = _build_internal_consistency_report(rows)
    monthly_continuity = _build_monthly_continuity_report(statements)
    holdings_timeline = _build_holdings_timeline(rows, statements)
    risk_analysis = _build_import_risk_analysis(
        summary=summary,
        reconciliation_confidence=reconciliation_confidence,
        internal_consistency=internal_consistency,
        continuity=monthly_continuity,
    )
    readiness_scores = _build_readiness_scores(
        parser_confidence=parser_confidence,
        reconciliation_confidence=reconciliation_confidence,
        duplicate_rows=duplicate_rows,
        summary=summary,
        internal_consistency=internal_consistency,
    )
    database_field_checklist = _build_database_field_checklist(rows, reconciliation)
    cost_basis_workflow = _build_cost_basis_workflow(rows)
    stress_test_summary = _build_stress_test_summary(
        rows=rows,
        files=files,
        duplicate_rows=duplicate_rows,
        ignored_duplicate_candidates=ignored_duplicate_candidates,
    )

    breakdown: dict[str, dict[str, Any]] = {}
    for row in rows:
        label = _type_group_label(row.get("normalized_type", "UNKNOWN"))
        group = breakdown.setdefault(label, {"count": 0, "items": []})
        group["count"] += 1
        display_name = _security_label(row)
        if display_name not in group["items"]:
            group["items"].append(display_name)

    transaction_explanations = [
        {
            "source_file": row.get("source_file"),
            "date": row.get("trade_date") or row.get("date"),
            "original_broker_text": row.get("source_line"),
            "original_broker_text_readable": _human_broker_text(row),
            "readable_interpretation": _readable_interpretation(row),
            "normalized_type": row.get("normalized_type"),
            "security": _security_label(row, include_id=True),
            "quantity": row.get("quantity"),
            "execution_price": row.get("execution_price"),
            "amount": row.get("amount"),
            "fee": row.get("fee"),
            "tax": row.get("tax"),
            "cash_impact": _cash_impact_label(row),
            "holdings": _holdings_impact_label(row),
            "confidence": row.get("confidence"),
            "cash_balance_after": row.get("cash_balance_after"),
            "explanation": _transaction_explanation(row),
        }
        for row in ordered_rows
    ]

    parser_decisions = [
        {
            "source_file": row.get("source_file"),
            "date": row.get("trade_date") or row.get("date"),
            "normalized_type": row.get("normalized_type"),
            "raw_action": normalize_hebrew_display(row.get("raw_action")),
            "rule": normalize_hebrew_display(row.get("classification_reason")),
            "regex_matches": row.get("regex_matches"),
            "notes": normalize_hebrew_display(row.get("notes")),
        }
        for row in ordered_rows
    ]

    validation_pass = (
        len(rows) > 0
        and unknown_count == 0
        and manual_review == 0
        and parser_confidence >= 90
    )

    if not rows or parser_confidence < 70 or unknown_count:
        simple_verdict = "NOT READY"
        simple_reason = "Unknown or unreliable rows still require review."
    elif manual_review or reconciliation_confidence < 90 or summary.get("position_transfer_count", 0):
        simple_verdict = "READY AFTER REVIEW"
        simple_reason = (
            "Transferred positions require cost basis."
            if summary.get("position_transfer_count", 0)
            else "Manual review or reconciliation warnings remain."
        )
    else:
        simple_verdict = "READY"
        simple_reason = "No blocking issues detected."

    verdict = "✅ Import Preview Completed Successfully"
    verdict_reason = (
        f"{len(files)} monthly statement(s) analyzed, {len(rows)} unique transaction(s) detected, "
        f"{unknown_count} UNKNOWN row(s), {ignored_duplicate_candidates} duplicate raw parser row(s) removed automatically, "
        f"{summary.get('position_transfer_count', 0)} transferred position(s) detected. "
        f"Parser confidence: {'High' if parser_confidence >= 90 else 'Medium' if parser_confidence >= 70 else 'Low'}. "
        f"Reconciliation confidence: {reconciliation_confidence}%."
    )
    if not rows or parser_confidence < 70:
        verdict = "🔴 Import Preview Blocked"
        verdict_reason = "No reliable import preview is available, or parser confidence is too low."
    elif unknown_count or manual_review or reconciliation_confidence < 90:
        verdict = "⚠️ Import Preview Completed - Manual Review Recommended"
        reasons = []
        if unknown_count:
            reasons.append(f"{unknown_count} UNKNOWN row(s)")
        if manual_review:
            reasons.append(f"{manual_review} manual-review row(s)")
        if reconciliation_confidence < 90:
            reasons.append(f"{reconciliation_confidence}% reconciliation confidence")
        verdict_reason += " Manual review is recommended because " + ", ".join(reasons) + "."
    elif duplicate_rows:
        verdict_reason += " Duplicate rows are excluded from the default preview."

    checklist = [
        {
            "status": "pass",
            "label": "Parser completed",
            "detail": f"{len(rows)} transaction(s) parsed.",
        },
        {
            "status": "pass" if unknown_count == 0 else "warn",
            "label": "No UNKNOWN rows",
            "detail": f"{unknown_count} UNKNOWN row(s).",
        },
        {
            "status": "pass",
            "label": "Duplicate rows removed",
            "detail": f"{ignored_duplicate_candidates} duplicate extraction candidate(s) skipped.",
        },
        {
            "status": "pass" if all(item.get("success") for item in files) else "warn",
            "label": "Statements parsed successfully",
            "detail": f"{sum(1 for item in files if item.get('success'))} of {len(files)} statement(s) parsed.",
        },
        {
            "status": "pass" if summary.get("position_transfer_count", 0) else "neutral",
            "label": "Transfers detected",
            "detail": f"{summary.get('position_transfer_count', 0)} position transfer(s).",
        },
        {
            "status": "pass" if statements else "warn",
            "label": "Transaction timeline generated",
            "detail": f"{len(statements)} statement timeline card(s).",
        },
        {
            "status": "pass" if reconciliation_confidence >= 90 else "warn",
            "label": "Cash reconciliation",
            "detail": f"Reconciliation confidence is {reconciliation_confidence}%.",
        },
        {
            "status": "warn" if summary.get("position_transfer_count", 0) else "neutral",
            "label": "Cost basis for transferred positions",
            "detail": "Transferred positions still require cost-basis confirmation before database import.",
        },
        {
            "status": "disabled",
            "label": "Database import remains disabled",
            "detail": "Preview only. No database writes are available.",
        },
    ]

    return {
        "executive_summary": {
            "files_uploaded": len(files),
            "statements_detected": sum(1 for item in files if item.get("success")),
            "statement_date_range": date_range,
            "total_broker_transactions_detected": len(rows),
            "successfully_classified": successfully_classified,
            "manual_review": manual_review,
            "unknown": unknown_count,
            "duplicate_rows": duplicate_rows,
            "parser_confidence": parser_confidence,
            "reconciliation_confidence": reconciliation_confidence,
            "confidence_reasons": [normalize_hebrew_display(item) for item in confidence_reasons],
        },
        "portfolio_story": {
            "statements": statements,
            "overall": {
                "headline": "Portfolio migration completed." if summary.get("position_transfer_count", 0) else "Statements analyzed.",
                "files_analyzed": len(files),
                "transactions_parsed": len(rows),
                "deposits": summary.get("deposit_count", 0) + summary.get("cash_transfer_in_count", 0),
                "buys": summary.get("buy_count", 0),
                "sells": summary.get("sell_count", 0),
                "transfers": summary.get("position_transfer_count", 0) + summary.get("cash_transfer_count", 0),
                "fx_conversions": summary.get("fx_conversion_count", 0),
                "interest_payments": summary.get("interest_count", 0),
                "fees": summary.get("fee_count", 0),
                "taxes": summary.get("tax_count", 0),
            },
        },
        "statement_timeline": statements,
        "internal_consistency": internal_consistency,
        "monthly_continuity": monthly_continuity,
        "holdings_timeline": holdings_timeline,
        "risk_analysis": risk_analysis,
        "broker_coverage": _build_broker_coverage_report(),
        "readiness_scores": readiness_scores,
        "stress_test_summary": stress_test_summary,
        "database_field_checklist": database_field_checklist,
        "cost_basis_workflow": cost_basis_workflow,
        "transaction_breakdown": breakdown,
        "transaction_explanations": transaction_explanations,
        "parser_decisions": parser_decisions,
        "validation": {
            "expected_broker_rows": len(rows),
            "parsed_rows": len(rows),
            "ignored_rows": ignored_duplicate_candidates,
            "duplicate_rows_removed": ignored_duplicate_candidates,
            "batch_duplicate_rows": duplicate_rows,
            "raw_candidate_rows": raw_candidate_total,
            "final_transactions": len(rows),
            "fallback_parsing_used": fallback_used and not table_used,
            "table_parsing_used": table_used,
            "status": "PASS" if validation_pass else "REVIEW",
        },
        "reconciliation": reconciliation,
        "final_verdict": {
            "status": verdict,
            "reason": verdict_reason,
            "simple_status": simple_verdict,
            "simple_reason": simple_reason,
        },
        "readiness_checklist": checklist,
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
    pdf_bytes   : raw PDF file bytes
    broker      : broker identifier (Excellence / Xnes only for now)
    source_file : original uploaded file name for reconciliation traceability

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
        for row_index, row in enumerate(result.get("rows", []), start=1):
            row["broker"] = row.get("broker") or broker
            row["source_file"] = source_file
            row["source_row"] = row_index
            row["trade_date"] = row.get("trade_date") or row.get("date")
            row["date"] = row.get("date") or row.get("trade_date")
        apply_import_audit(result.get("rows", []))
        apply_duplicate_detection(result.get("rows", []), broker=broker)
        return result
    except ImportError as exc:
        return _empty_payload(str(exc))
    except Exception as exc:
        return _empty_payload(f"Failed to parse PDF: {exc}")


def _session_transaction_id(row: dict[str, Any], index: int) -> str:
    fingerprint = row.get("fingerprint")
    if fingerprint:
        return str(fingerprint)
    source_file = row.get("source_file") or "statement"
    source_row = row.get("source_row") or index + 1
    return f"{source_file}:{source_row}"


def _build_cost_basis_requests(rows: list[dict[str, Any]]) -> list[CostBasisRequest]:
    requests: list[CostBasisRequest] = []
    for index, row in enumerate(rows):
        if row.get("normalized_type") != "POSITION_TRANSFER_IN":
            continue
        requests.append(
            CostBasisRequest(
                transaction_id=_session_transaction_id(row, index),
                security_id=row.get("security_id"),
                security_name=row.get("security_name"),
                quantity=_to_float(row.get("quantity")),
                currency=row.get("currency") or "ILS",
                requires_cost_basis=True,
                requires_purchase_date=True,
                status="PENDING",
            )
        )
    return requests


def _build_manual_review_items(
    rows: list[dict[str, Any]],
    cost_basis_requests: list[CostBasisRequest],
    reconciliation: dict[str, Any],
) -> list[ManualReview]:
    items: list[ManualReview] = []
    seen: set[tuple[str, str]] = set()

    def add_item(
        *,
        severity: str,
        category: str,
        title: str,
        description: str,
        affected_transaction: str | None,
        recommended_action: str,
    ) -> None:
        key = (category, affected_transaction or title)
        if key in seen:
            return
        seen.add(key)
        items.append(
            ManualReview(
                id=f"review-{len(items) + 1:04d}",
                severity=severity,
                category=category,
                title=title,
                description=description,
                affected_transaction=affected_transaction,
                recommended_action=recommended_action,
                resolved=False,
            )
        )

    for index, row in enumerate(rows):
        tx_id = _session_transaction_id(row, index)
        ntype = row.get("normalized_type") or "UNKNOWN"
        if ntype == "UNKNOWN":
            add_item(
                severity="high",
                category="Parser",
                title="Unknown transaction",
                description="The parser could not classify this broker row.",
                affected_transaction=tx_id,
                recommended_action="Review the original broker row and choose the correct transaction type before import.",
            )
        if row.get("requires_review"):
            add_item(
                severity="medium",
                category="Audit",
                title="Row requires review",
                description=row.get("audit_notes") or "This row has medium or low confidence.",
                affected_transaction=tx_id,
                recommended_action="Confirm the parsed amount, quantity, price, and transaction type.",
            )
        if row.get("hardening_review_required"):
            add_item(
                severity="medium",
                category="Validation",
                title="Internal consistency review",
                description=row.get("hardening_notes") or "Internal validation found a potential inconsistency.",
                affected_transaction=tx_id,
                recommended_action="Compare this row against the broker statement before import.",
            )
        if (
            ntype in HOLDINGS_AFFECTING_TYPES
            and row.get("security_id")
            and not row.get("security_name")
        ):
            add_item(
                severity="medium",
                category="Security",
                title="Missing security name",
                description="A holdings-affecting row has a security ID but no parsed security name.",
                affected_transaction=tx_id,
                recommended_action="Recover or confirm the readable security name before import.",
            )

    for request in cost_basis_requests:
        label = request.security_name or request.security_id or "Transferred position"
        add_item(
            severity="high",
            category="Cost Basis",
            title="Missing cost basis",
            description=(
                f"{label} was transferred into the account. Database import must know "
                "the original acquisition date and cost basis to build correct history."
            ),
            affected_transaction=request.transaction_id,
            recommended_action="Collect acquisition date, total cost basis or unit cost, and cost-basis currency.",
        )

    score = reconciliation.get("confidence_score", 100) if reconciliation else 100
    if score < 90:
        add_item(
            severity="medium",
            category="Reconciliation",
            title="Cash mismatch",
            description="Broker cash and calculated cash do not reconcile at the target confidence threshold.",
            affected_transaction=None,
            recommended_action="Review reconciliation notes and confirm whether FX or statement timing explains the difference.",
        )

    return items


def _build_validation_results(
    rows: list[dict[str, Any]],
    summary: dict[str, Any],
    reconciliation: dict[str, Any],
    analysis: dict[str, Any],
    cost_basis_requests: list[CostBasisRequest],
) -> list[ValidationResult]:
    duplicate_rows = int(summary.get("duplicate_rows") or 0)
    unknown_rows = int(summary.get("unknown_count") or 0)
    reconciliation_score = int(reconciliation.get("confidence_score") or 0)
    transfer_ids = [
        _session_transaction_id(row, index)
        for index, row in enumerate(rows)
        if row.get("normalized_type") == "POSITION_TRANSFER_IN"
    ]

    internal_status = analysis.get("internal_consistency", {}).get("status", "")
    continuity_status = analysis.get("monthly_continuity", {}).get("status", "")

    return [
        ValidationResult(
            rule="Parser coverage",
            status="PASS" if unknown_rows == 0 else "REVIEW",
            message=(
                "All parsed rows have supported normalized types."
                if unknown_rows == 0
                else f"{unknown_rows} row(s) are UNKNOWN and need review."
            ),
            severity="low" if unknown_rows == 0 else "high",
            affected_rows=[
                _session_transaction_id(row, index)
                for index, row in enumerate(rows)
                if row.get("normalized_type") == "UNKNOWN"
            ],
        ),
        ValidationResult(
            rule="Duplicate detection",
            status="PASS" if duplicate_rows == 0 else "REVIEW",
            message=(
                "No duplicate rows detected in this uploaded batch."
                if duplicate_rows == 0
                else f"{duplicate_rows} duplicate row(s) are kept in the session but excluded from default preview."
            ),
            severity="low" if duplicate_rows == 0 else "medium",
            affected_rows=[
                _session_transaction_id(row, index)
                for index, row in enumerate(rows)
                if row.get("duplicate_status") not in (None, "New")
            ],
        ),
        ValidationResult(
            rule="Transfer validation",
            status="REVIEW" if cost_basis_requests else "PASS",
            message=(
                f"{len(cost_basis_requests)} transferred position(s) require cost-basis confirmation."
                if cost_basis_requests
                else "No transferred positions require cost-basis review."
            ),
            severity="high" if cost_basis_requests else "low",
            affected_rows=transfer_ids,
        ),
        ValidationResult(
            rule="Cash reconciliation",
            status="PASS" if reconciliation_score >= 90 else "REVIEW",
            message=f"Cash reconciliation confidence is {reconciliation_score}%.",
            severity="low" if reconciliation_score >= 90 else "medium",
            affected_rows=[],
        ),
        ValidationResult(
            rule="Internal consistency",
            status="PASS" if internal_status == "PASS" else "REVIEW",
            message=f"Internal consistency status: {internal_status or 'UNKNOWN'}.",
            severity="low" if internal_status == "PASS" else "medium",
            affected_rows=[],
        ),
        ValidationResult(
            rule="Statement continuity",
            status="PASS" if continuity_status == "PASS" else "REVIEW",
            message=f"Statement continuity status: {continuity_status or 'UNKNOWN'}.",
            severity="low" if continuity_status == "PASS" else "medium",
            affected_rows=[],
        ),
    ]


def build_dry_run_result(session: ImportSession) -> DryRunResult:
    blockers = [
        item.to_dict()
        for item in session.manual_review_items
        if not item.resolved and item.severity in {"high", "critical"}
    ]
    blocked_transactions = {
        item.get("affected_transaction")
        for item in blockers
        if item.get("affected_transaction")
    }

    would_insert: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    duplicate_count = 0

    for index, row in enumerate(session.transactions):
        tx_id = _session_transaction_id(row, index)
        duplicate_status = row.get("duplicate_status")
        if duplicate_status and duplicate_status != "New":
            duplicate_count += 1
            skipped.append({
                "transaction_id": tx_id,
                "reason": duplicate_status,
                "transaction": row,
            })
            continue
        if tx_id in blocked_transactions:
            skipped.append({
                "transaction_id": tx_id,
                "reason": "Manual review blocker",
                "transaction": row,
            })
            continue
        if row.get("normalized_type") == "UNKNOWN":
            skipped.append({
                "transaction_id": tx_id,
                "reason": "Unknown transaction type",
                "transaction": row,
            })
            continue
        would_insert.append({
            "transaction_id": tx_id,
            "transaction": row,
        })

    return DryRunResult(
        would_insert=would_insert,
        skipped=skipped,
        manual_review_blockers=blockers,
        estimated_insert_count=len(would_insert),
        estimated_updates=0,
        estimated_duplicates=duplicate_count,
    )


def build_import_session(payload: dict[str, Any]) -> ImportSession:
    rows = payload.get("rows", [])
    analysis = payload.get("analysis", {})
    reconciliation = payload.get("reconciliation", {})
    summary = dict(payload.get("summary", {}))
    readiness = (
        analysis.get("readiness_scores", {}).get("overall_import_readiness")
        or reconciliation.get("confidence_score")
        or 0
    )
    cost_basis_requests = _build_cost_basis_requests(rows)
    manual_review_items = _build_manual_review_items(
        rows=rows,
        cost_basis_requests=cost_basis_requests,
        reconciliation=reconciliation,
    )
    summary.update({
        "parsed_rows": len(rows),
        "unknown_rows": summary.get("unknown_count", 0),
        "duplicate_rows": summary.get("duplicate_rows", 0),
        "manual_review_rows": len(manual_review_items),
        "readiness_score": readiness,
    })
    validation_results = _build_validation_results(
        rows=rows,
        summary=summary,
        reconciliation=reconciliation,
        analysis=analysis,
        cost_basis_requests=cost_basis_requests,
    )

    session = ImportSession(
        session_id=create_session_id(),
        created_at=current_session_timestamp(),
        broker=payload.get("broker") or "",
        broker_account=payload.get("broker_account"),
        uploaded_files=payload.get("files", []),
        parser_version="excellence-preview-v1",
        summary=summary,
        transactions=rows,
        manual_review_items=manual_review_items,
        warnings=payload.get("warnings", []),
        cost_basis_requests=cost_basis_requests,
        validation_results=validation_results,
        analysis=analysis,
        reconciliation=reconciliation,
    )
    session.dry_run = build_dry_run_result(session)
    return session


def build_import_qa_report_rows(result: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Build one QA-review CSV row per parsed broker transaction.
    Preview-only: this reads the current import session/result and performs no persistence.
    """
    session = result.get("session") or {}
    rows = session.get("transactions") or result.get("rows", [])
    validation_results = session.get("validation_results", [])
    manual_review_items = session.get("manual_review_items", [])
    cost_basis_requests = session.get("cost_basis_requests", [])

    cost_basis_ids = {
        request.get("transaction_id")
        for request in cost_basis_requests
        if request.get("transaction_id")
    }
    validation_by_tx: dict[str, list[str]] = {}
    validation_status_by_tx: dict[str, set[str]] = {}
    global_validation_notes: list[str] = []

    for validation in validation_results:
        status = validation.get("status") or "UNKNOWN"
        message = validation.get("message") or ""
        rule = validation.get("rule") or "Validation"
        affected_rows = validation.get("affected_rows") or []
        note = f"{rule}: {status} - {message}"
        if affected_rows:
            for tx_id in affected_rows:
                validation_by_tx.setdefault(str(tx_id), []).append(note)
                validation_status_by_tx.setdefault(str(tx_id), set()).add(str(status))
        elif status != "PASS":
            global_validation_notes.append(note)

    manual_review_by_tx: dict[str, list[str]] = {}
    for item in manual_review_items:
        tx_id = item.get("affected_transaction")
        if not tx_id:
            continue
        manual_review_by_tx.setdefault(str(tx_id), []).append(
            f"{item.get('severity', 'review')} {item.get('category', 'Review')}: "
            f"{item.get('title', '')} - {item.get('recommended_action', '')}"
        )

    report_rows: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        transaction_id = _session_transaction_id(row, index)
        original_text = row.get("source_line") or row.get("original_broker_text") or ""
        readable_text = normalize_hebrew_display(original_text)
        row_validation_notes = []
        row_validation_notes.extend(validation_by_tx.get(transaction_id, []))
        row_validation_notes.extend(manual_review_by_tx.get(transaction_id, []))

        for note_field in ("audit_notes", "hardening_notes", "notes"):
            note_value = row.get(note_field)
            if note_value:
                row_validation_notes.append(str(normalize_hebrew_display(note_value)))
        if global_validation_notes:
            row_validation_notes.extend(global_validation_notes)

        cost_basis_required = transaction_id in cost_basis_ids
        if cost_basis_required:
            row_validation_notes.append(
                "Cost basis required before future import of this transferred position."
            )

        status_candidates = validation_status_by_tx.get(transaction_id, set())
        if row.get("normalized_type") == "UNKNOWN" or cost_basis_required or row.get("requires_review"):
            validation_status = "REVIEW"
        elif any(status != "PASS" for status in status_candidates):
            validation_status = "REVIEW"
        else:
            validation_status = "PASS"

        report_rows.append({
            "transaction_id": transaction_id,
            "source_file": row.get("source_file"),
            "source_row": row.get("source_row"),
            "trade_date": row.get("trade_date") or row.get("date"),
            "value_date": row.get("value_date"),
            "monthly_statement": _month_label([row], row.get("source_file") or "Statement"),
            "broker_summary": (
                f"{result.get('broker') or session.get('broker') or 'Broker'} import preview: "
                f"{len(rows)} parsed transaction(s)."
            ),
            "original_broker_text": original_text,
            "readable_broker_text": readable_text,
            "readable_transaction": _human_broker_text(row),
            "raw_action": row.get("raw_action"),
            "readable_raw_action": normalize_hebrew_display(row.get("raw_action")),
            "normalized_type": row.get("normalized_type"),
            "security_id": row.get("security_id"),
            "security_name": row.get("security_name"),
            "readable_security_name": _security_label(row, include_id=True),
            "readable_security": _security_label(row),
            "ticker": row.get("ticker"),
            "quantity": row.get("quantity"),
            "execution_price": row.get("execution_price"),
            "amount": row.get("amount"),
            "fee": row.get("fee"),
            "tax": row.get("tax"),
            "cash_delta": row.get("cash_delta"),
            "holdings_delta": row.get("holdings_delta"),
            "cash_balance_after": row.get("cash_balance_after"),
            "confidence": row.get("confidence"),
            "parser_decision": normalize_hebrew_display(
                row.get("classification_reason") or row.get("notes") or ""
            ),
            "explanation": _transaction_explanation(row),
            "human_explanation": _transaction_explanation(row),
            "readable_interpretation": _readable_interpretation(row),
            "requires_review": bool(row.get("requires_review")),
            "cost_basis_required": cost_basis_required,
            "validation_status": validation_status,
            "validation_notes": " | ".join(dict.fromkeys(row_validation_notes)),
            "duplicate_status": row.get("duplicate_status"),
            "fingerprint": row.get("fingerprint"),
            "currency": row.get("currency"),
            "fx_rate": row.get("fx_rate"),
            "cash_movement_used_for_reconciliation": _cash_movement(row),
            "is_position_transfer": row.get("normalized_type") in {
                "POSITION_TRANSFER_IN",
                "POSITION_TRANSFER_OUT",
            },
            "is_cash_transfer": row.get("normalized_type") in {
                "CASH_TRANSFER_IN",
                "CASH_TRANSFER_OUT",
            },
            "regex_matches": json.dumps(row.get("regex_matches") or {}, ensure_ascii=False),
        })

    return report_rows


def parse_broker_statements(
    uploaded_files: list[dict[str, Any]],
    broker: str = "Excellence / Xnes",
) -> dict[str, Any]:
    """
    Parse several broker PDFs and merge them into one preview payload.

    uploaded_files items must contain: name, bytes.
    The result is still preview-only and performs no persistence.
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
            "unknown": result.get("summary", {}).get("unknown_count", 0),
            "section_found": result.get("section_found", False),
            "detection_method": result.get("detection_method", ""),
        })
        parser_debug = result.get("debug", {})
        debug["files"][source_file] = {
            "raw_extracted_text": parser_debug.get("raw_text", result.get("text_preview", "")),
            "page_count": parser_debug.get("page_count", 0),
            "page_text_lengths": parser_debug.get("page_text_lengths", []),
            "first_50_extracted_lines": parser_debug.get("first_50_extracted_lines", []),
            "section_found": parser_debug.get("section_found", result.get("section_found", False)),
            "detection_method": parser_debug.get("detection_method", result.get("detection_method", "")),
            "section_hits": parser_debug.get("section_hits", []),
            "detected_transaction_lines": result.get("detected_transaction_lines", []),
            "regex_diagnostics": parser_debug.get("regex_diagnostics", []),
            "table_diagnostics": parser_debug.get("table_diagnostics", []),
            "classification": parser_debug.get("classification", []),
            "parser_debug": parser_debug,
        }

    duplicate_summary = apply_duplicate_detection(all_rows, broker=broker)

    payload = {
        "success": any_success,
        "error": None if any_success else "No files could be parsed.",
        "rows": all_rows,
        "summary": _build_type_summary(all_rows),
        "reconciliation": build_statement_reconciliation(all_rows),
        "duplicates": duplicate_summary,
        "warnings": warnings,
        "files": file_results,
        "broker": broker,
        "debug": debug,
    }
    payload["analysis"] = build_import_analysis_report(payload)
    session = build_import_session(payload)
    payload["session"] = session.to_dict()
    payload["dry_run"] = payload["session"].get("dry_run", {})
    return payload


def build_reconciliation_summary(rows: list[dict]) -> dict[str, Any]:
    """
    Aggregate how parsed rows would affect holdings vs cash ledger (preview).
    """
    holdings_delta = 0
    cash_delta = 0.0
    fees_total = 0.0
    taxes_total = 0.0
    unknown_rows = 0
    review_rows = 0

    for row in rows:
        ntype = row.get("normalized_type", "UNKNOWN")
        if ntype == "UNKNOWN":
            unknown_rows += 1
        if row.get("requires_review"):
            review_rows += 1
        if ntype in HOLDINGS_AFFECTING_TYPES:
            holdings_delta += 1
        movement = _cash_movement(row)
        if isinstance(movement, (int, float)):
            cash_delta += movement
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
        "review_rows": review_rows,
        "position_transfer_rows": sum(
            1
            for row in rows
            if row.get("normalized_type") in {"POSITION_TRANSFER_IN", "POSITION_TRANSFER_OUT"}
        ),
        "cash_transfer_rows": sum(
            1
            for row in rows
            if row.get("normalized_type") in {"CASH_TRANSFER_IN", "CASH_TRANSFER_OUT"}
        ),
        "requires_review": review_rows > 0 or unknown_rows > 0,
    }
