"""
Excellence / Xnes (Phoenix) monthly statement PDF parser.

Preview-only: extracts and classifies rows from Hebrew broker statements.
The parser is intentionally layout-tolerant because Hebrew PDF extraction is
often inconsistent across statement versions.
"""

from __future__ import annotations

import io
import re
from dataclasses import asdict, dataclass, field
from typing import Any

try:
    import pdfplumber
except ImportError:  # pragma: no cover
    pdfplumber = None


TRANSACTION_SECTION_MARKERS = (
    "פירוט תנועות",
    "פירוט תנועות בחשבון",
    "תנועות בחשבון",
)

DATE_PATTERN = re.compile(r"\b(\d{1,2}[./]\d{1,2}[./]\d{2,4})\b")
DATE_AT_START_PATTERN = re.compile(r"^\s*\d{1,2}[./]\d{1,2}[./]\d{2,4}\b")
TIME_PATTERN = re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?\b")
NUMBER_PATTERN = re.compile(r"(?<![\w./])-?\d{1,3}(?:,\d{3})*(?:\.\d+)?(?![\w/])|(?<![\w./])-?\d+(?:\.\d+)?(?![\w/])")
SECURITY_NUMBER_PATTERN = re.compile(r"\b\d{4,9}\b")
US_TICKER_PATTERN = re.compile(r"\b[A-Z]{1,5}(?:\.[A-Z])?\b")
HEBREW_PATTERN = re.compile(r"[א-ת]")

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
    "UNKNOWN",
)

HOLDINGS_TYPES = frozenset({"BUY", "SELL"})
CASH_LEDGER_TYPES = frozenset({
    "DEPOSIT",
    "WITHDRAWAL",
    "FEE",
    "TAX",
    "INTEREST",
    "BENEFIT",
    "FX_CONVERSION",
    "CASH_ADJUSTMENT",
})

ACTION_PATTERNS: tuple[tuple[str, str, str], ...] = (
    ("FX_CONVERSION", r"חיוב במט[\"״']?ח|זיכוי במט[\"״']?ח|דולר\s+ארה[\"״']?ב", "fx action"),
    ("BUY", r"ק/חו[\"״']?ל|ק/רציף|קניה|קנייה", "buy action"),
    ("SELL", r"מ/חו[\"״']?ל|מכירה", "sell action"),
    ("DEPOSIT", r"הפקדה(?:\s+לבנק)?", "deposit action"),
    ("WITHDRAWAL", r"העברה", "transfer action, direction inferred from amount"),
    ("FEE", r"מש/עמל|עמלה", "fee action"),
    ("TAX", r"מס(?:\s+עתידי|\s+לשלם|\s+ששולם)?", "tax action"),
    ("INTEREST", r"ריבית", "interest action"),
    ("BENEFIT", r"הטבה", "benefit action"),
    ("CASH_ADJUSTMENT", r"תיקון|יתרה|החזר", "cash adjustment action"),
)


@dataclass
class ParsedStatementRow:
    date: str | None = None
    source_file: str = ""
    security_id: str | None = None
    security_name: str | None = None
    raw_action: str = ""
    action_type_raw: str = ""
    normalized_type: str = "UNKNOWN"
    quantity: float | None = None
    execution_price: float | None = None
    amount: float | None = None
    fee: float | None = None
    tax: float | None = None
    cash_delta: float | None = None
    holdings_delta: str = "—"
    cash_balance_after: float | None = None
    value_date: str | None = None
    confidence: str = "low"
    notes: str = ""
    classification_reason: str = ""
    regex_matches: dict[str, Any] = field(default_factory=dict)
    source_line: str = ""

    # Backward-compatible preview fields used by the first importer UI.
    holdings_impact: str = "—"
    cash_impact: str = "—"
    fees_impact: str = "—"
    taxes_impact: str = "—"
    balance_note: str = "—"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _parse_number(text: str | None) -> float | None:
    if text is None:
        return None
    cleaned = (
        str(text)
        .strip()
        .replace(",", "")
        .replace("₪", "")
        .replace("$", "")
        .replace("|", "")
    )
    if not cleaned or cleaned in {"-", "—", "N/A"}:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _clean_line(line: str) -> str:
    return re.sub(r"\s+", " ", str(line or "").replace("\u200f", "").replace("\u200e", "")).strip()


def _extract_pdf_text(pdf_bytes: bytes) -> tuple[str, list[str]]:
    if pdfplumber is None:
        raise ImportError(
            "pdfplumber is required for PDF import. Install with: pip install pdfplumber"
        )

    pages: list[str] = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            text = page.extract_text(x_tolerance=2, y_tolerance=3) or ""
            pages.append(text)

    return "\n".join(pages), pages


def _extract_tables(pdf_bytes: bytes) -> list[list[list[str | None]]]:
    if pdfplumber is None:
        return []

    tables: list[list[list[str | None]]] = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as tables_pdf:
        for page in tables_pdf.pages:
            for table in page.extract_tables() or []:
                if table:
                    tables.append(table)
    return tables


def _contains_transaction_section_marker(line: str) -> bool:
    compact = _clean_line(line)
    if any(marker in compact for marker in TRANSACTION_SECTION_MARKERS):
        return True
    return "פירוט" in compact and "תנוע" in compact


def _is_section_boundary(line: str) -> bool:
    boundaries = (
        "סיכום החזקות",
        "יתרות ניירות ערך",
        "סיכום חשבון",
        "ריכוז יתרות",
        "דף ",
        "עמוד ",
    )
    return any(marker in line for marker in boundaries) and not DATE_PATTERN.search(line)


def _looks_like_transaction_line(line: str) -> bool:
    cleaned = _clean_line(line)
    if len(cleaned) < 8:
        return False
    if not DATE_AT_START_PATTERN.search(cleaned):
        return False

    noise = ("סה\"כ", "סיכום", "יתרה לפתיחה", "יתרה לסגירה", "דף ", "עמוד ")
    if any(n in cleaned for n in noise):
        return False

    has_action = bool(_find_action_match(cleaned)["raw_action"])
    has_numbers = len(_extract_financial_numbers(cleaned, None)) >= 1
    return has_action or has_numbers or bool(HEBREW_PATTERN.search(cleaned))


def _dedupe_lines(lines: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for line in lines:
        cleaned = _clean_line(line)
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            unique.append(cleaned)
    return unique


def _find_transaction_lines(full_text: str, pages: list[str]) -> tuple[list[str], bool, str]:
    section_lines: list[str] = []
    fallback_lines: list[str] = []
    section_found = False

    for page_text in pages:
        in_section = False
        for raw_line in page_text.splitlines():
            line = _clean_line(raw_line)
            if not line:
                continue

            if _contains_transaction_section_marker(line):
                section_found = True
                in_section = True
                continue

            if _looks_like_transaction_line(line):
                fallback_lines.append(line)

            if in_section:
                if _is_section_boundary(line):
                    in_section = False
                    continue
                if _looks_like_transaction_line(line):
                    section_lines.append(line)

    if section_lines:
        return _dedupe_lines(section_lines), section_found, "section"

    all_date_first = [
        _clean_line(line)
        for line in full_text.splitlines()
        if _looks_like_transaction_line(line)
    ]
    lines = _dedupe_lines(fallback_lines + all_date_first)
    return lines, section_found, "date_fallback"


def _find_action_match(line: str) -> dict[str, str]:
    for normalized_type, pattern, reason in ACTION_PATTERNS:
        match = re.search(pattern, line)
        if match:
            return {
                "normalized_type": normalized_type,
                "raw_action": match.group(0),
                "pattern": pattern,
                "reason": reason,
            }
    return {
        "normalized_type": "UNKNOWN",
        "raw_action": "",
        "pattern": "",
        "reason": "No supported action pattern matched",
    }


def _extract_action_raw(line: str) -> str:
    return _find_action_match(line)["raw_action"]


def normalize_action(
    action_raw: str,
    line: str,
    amount: float | None,
) -> tuple[str, str, str]:
    """
    Returns (normalized_type, confidence, notes).
    Conservative: prefer UNKNOWN when ambiguous.
    """
    match = _find_action_match(line)
    raw = (action_raw or match["raw_action"] or "").strip()

    if not raw:
        return "UNKNOWN", "low", "Could not identify action type"

    normalized_type = match["normalized_type"]
    if normalized_type == "WITHDRAWAL":
        if amount is not None and amount < 0:
            return "WITHDRAWAL", "medium", "Transfer with negative amount"
        if amount is not None and amount > 0:
            return "DEPOSIT", "medium", "Transfer with positive amount"
        return "UNKNOWN", "low", "Transfer direction unclear from amount"

    if normalized_type == "FX_CONVERSION":
        return normalized_type, "medium", "FX-related movement; verify currency legs"

    if normalized_type == "CASH_ADJUSTMENT":
        return normalized_type, "low", "Manual or adjustment entry; review carefully"

    return normalized_type, "high", match["reason"]


def _extract_security_id(line: str, action_raw: str = "") -> str | None:
    search_area = line
    if action_raw and action_raw in line:
        search_area = line.split(action_raw, 1)[0]

    scrubbed = DATE_PATTERN.sub(" ", search_area)
    scrubbed = TIME_PATTERN.sub(" ", scrubbed)

    numeric_match = SECURITY_NUMBER_PATTERN.search(scrubbed)
    if numeric_match:
        return numeric_match.group(0)

    ticker_match = US_TICKER_PATTERN.search(scrubbed)
    if ticker_match:
        token = ticker_match.group(0)
        if token not in {"USD", "ILS", "NIS"}:
            return token
    return None


def _extract_security_name(line: str, action_raw: str, security_id: str | None) -> str | None:
    cleaned = _clean_line(line)
    for token in (action_raw, security_id):
        if token:
            cleaned = cleaned.replace(token, " ")
    cleaned = DATE_PATTERN.sub(" ", cleaned)
    cleaned = TIME_PATTERN.sub(" ", cleaned)
    cleaned = re.sub(NUMBER_PATTERN, " ", cleaned)

    ignored = {
        "פירוט תנועות",
        "דולר ארהב",
        "דולר ארה",
        "הפקדה",
        "העברה",
        "עמלה",
        "ריבית",
        "מס",
    }
    hebrew_chunks = re.findall(r"[א-ת][א-ת\s\"״'./-]{1,60}", cleaned)
    candidates = [
        _clean_line(c)
        for c in hebrew_chunks
        if len(_clean_line(c)) >= 3 and _clean_line(c) not in ignored
    ]
    if not candidates:
        return None
    return max(candidates, key=len)


def _extract_financial_numbers(line: str, security_id: str | None) -> list[float]:
    scrubbed = DATE_PATTERN.sub(" ", line)
    scrubbed = TIME_PATTERN.sub(" ", scrubbed)
    if security_id:
        scrubbed = re.sub(rf"\b{re.escape(security_id)}\b", " ", scrubbed, count=1)

    values: list[float] = []
    for match in NUMBER_PATTERN.findall(scrubbed):
        parsed = _parse_number(match)
        if parsed is not None:
            values.append(parsed)
    return values


def _extract_numbers(line: str) -> list[float]:
    return _extract_financial_numbers(line, _extract_security_id(line))


def _assign_numeric_fields(
    line: str,
    normalized_type: str,
    numbers: list[float],
) -> dict[str, float | None]:
    """
    Heuristic assignment when table structure is unknown.
    Excellence rows typically end with amount/fee/tax/balance/value-date style fields,
    but not every statement exposes all columns in the same order.
    """
    result = {
        "quantity": None,
        "execution_price": None,
        "amount": None,
        "fee": None,
        "tax": None,
        "cash_balance_after": None,
    }

    if not numbers:
        return result

    if len(numbers) >= 1:
        result["cash_balance_after"] = numbers[-1]

    if normalized_type in HOLDINGS_TYPES:
        if len(numbers) >= 1:
            result["quantity"] = abs(numbers[0])
        if len(numbers) >= 2:
            result["execution_price"] = numbers[1]
        if len(numbers) >= 4:
            middle = numbers[2:-1]
            amount_idx = max(range(len(middle)), key=lambda idx: abs(middle[idx]))
            result["amount"] = middle[amount_idx]
            if amount_idx + 1 < len(middle):
                result["fee"] = middle[amount_idx + 1]
            if amount_idx + 2 < len(middle):
                result["tax"] = middle[amount_idx + 2]
        elif len(numbers) >= 3:
            result["amount"] = numbers[2]
        elif len(numbers) >= 2:
            result["amount"] = numbers[-1]
    elif normalized_type in {"FEE", "TAX"}:
        amount = numbers[-2] if len(numbers) >= 2 else numbers[0]
        result["amount"] = amount
        if normalized_type == "FEE":
            result["fee"] = amount
        else:
            result["tax"] = amount
    elif normalized_type in CASH_LEDGER_TYPES or normalized_type == "UNKNOWN":
        result["amount"] = numbers[-2] if len(numbers) >= 2 else numbers[0]

    if "עמל" in line and result["fee"] is None and len(numbers) >= 2:
        result["fee"] = numbers[-2]

    if "מס" in line and result["tax"] is None and len(numbers) >= 2:
        result["tax"] = numbers[-2]

    return result


def _fmt_money(value: float) -> str:
    return f"₪{value:,.2f}"


def _compute_impacts(row: ParsedStatementRow) -> None:
    label = row.security_name or row.security_id or ""
    qty = row.quantity
    amt = row.amount
    fee = row.fee or 0.0
    tax = row.tax or 0.0
    ntype = row.normalized_type

    if ntype == "BUY":
        row.holdings_delta = f"+{qty:g} {label}".strip() if qty else "Review quantity"
        row.holdings_impact = row.holdings_delta
        cash_out = (amt or 0.0) + fee + tax
        row.cash_delta = -abs(cash_out) if cash_out else None
    elif ntype == "SELL":
        row.holdings_delta = f"-{qty:g} {label}".strip() if qty else "Review quantity"
        row.holdings_impact = row.holdings_delta
        cash_in = (amt or 0.0) - fee - tax
        row.cash_delta = abs(cash_in) if cash_in else None
    elif ntype in CASH_LEDGER_TYPES:
        row.holdings_delta = "—"
        row.holdings_impact = "—"
        row.cash_delta = amt
    else:
        row.holdings_delta = "Review"
        row.holdings_impact = "Review"
        row.cash_delta = None
        if not row.notes:
            row.notes = "Unclassified — manual review required"

    if row.cash_delta is not None:
        sign = "+" if row.cash_delta >= 0 else ""
        row.cash_impact = f"{sign}{_fmt_money(row.cash_delta)}"
    else:
        row.cash_impact = "Review" if ntype == "UNKNOWN" else "—"

    if fee:
        row.fees_impact = _fmt_money(fee)
    if tax:
        row.taxes_impact = _fmt_money(tax)
    if row.cash_balance_after is not None:
        row.balance_note = f"Balance after: {_fmt_money(row.cash_balance_after)}"


def _parse_line(line: str) -> ParsedStatementRow:
    cleaned = _clean_line(line)
    dates = DATE_PATTERN.findall(cleaned)
    date = dates[0] if dates else None
    value_date = dates[-1] if len(dates) > 1 else None

    action_match = _find_action_match(cleaned)
    action_raw = action_match["raw_action"]
    security_id = _extract_security_id(cleaned, action_raw)
    numbers = _extract_financial_numbers(cleaned, security_id)

    amount_guess = numbers[-2] if len(numbers) >= 2 else (numbers[0] if numbers else None)
    normalized_type, confidence, norm_notes = normalize_action(action_raw, cleaned, amount_guess)
    numeric = _assign_numeric_fields(cleaned, normalized_type, numbers)
    security_name = _extract_security_name(cleaned, action_raw, security_id)

    notes_parts = []
    if norm_notes:
        notes_parts.append(norm_notes)
    if not security_id and normalized_type in HOLDINGS_TYPES:
        notes_parts.append("Security ID not detected")
        confidence = "low" if confidence == "high" else confidence
    if normalized_type == "UNKNOWN":
        notes_parts.append("Manual review required")

    row = ParsedStatementRow(
        date=date,
        security_id=security_id,
        security_name=security_name,
        raw_action=action_raw or "—",
        action_type_raw=action_raw or "—",
        normalized_type=normalized_type,
        quantity=numeric["quantity"],
        execution_price=numeric["execution_price"],
        amount=numeric["amount"],
        fee=numeric["fee"],
        tax=numeric["tax"],
        cash_balance_after=numeric["cash_balance_after"],
        value_date=value_date,
        confidence=confidence,
        notes="; ".join(dict.fromkeys(notes_parts)),
        classification_reason=action_match["reason"] if normalized_type != "UNKNOWN" else "No supported action pattern matched",
        regex_matches={
            "date": dates,
            "action_pattern": action_match["pattern"],
            "action_match": action_raw,
            "security_id": security_id,
            "numbers": numbers,
        },
        source_line=cleaned[:500],
    )
    _compute_impacts(row)
    return row


def _parse_table_rows(tables: list[list[list[str | None]]]) -> list[ParsedStatementRow]:
    rows: list[ParsedStatementRow] = []
    for table in tables:
        if len(table) < 2:
            continue
        header = _clean_line(" ".join(str(c or "") for c in table[0]))
        if "תנוע" not in header and "פירוט" not in header and "תאריך" not in header:
            continue

        for raw_row in table[1:]:
            cells = [_clean_line(str(c or "")) for c in raw_row]
            if not any(cells):
                continue
            line = " | ".join(c for c in cells if c)
            if _looks_like_transaction_line(line):
                rows.append(_parse_line(line))
    return rows


def _summary(rows: list[ParsedStatementRow]) -> dict[str, int]:
    counts = {t: 0 for t in NORMALIZED_TYPES}
    for row in rows:
        counts[row.normalized_type] = counts.get(row.normalized_type, 0) + 1

    return {
        "total_rows": len(rows),
        **{k.lower() + "_count": counts.get(k, 0) for k in NORMALIZED_TYPES},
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


def parse_excellence_pdf(pdf_bytes: bytes) -> dict[str, Any]:
    """
    Parse an Excellence/Xnes monthly PDF statement.

    Returns preview payload — no database writes.
    """
    full_text, pages = _extract_pdf_text(pdf_bytes)
    tables = _extract_tables(pdf_bytes)

    if not full_text.strip():
        return {
            "success": False,
            "error": "Could not extract text from PDF. The file may be scanned/image-only.",
            "rows": [],
            "summary": {},
            "warnings": ["No extractable text found."],
            "section_found": False,
            "detected_transaction_lines": [],
            "debug": {},
        }

    lines, section_found, detection_method = _find_transaction_lines(full_text, pages)
    parsed_rows: list[ParsedStatementRow] = _parse_table_rows(tables)

    table_lines = {row.source_line for row in parsed_rows}
    for line in lines:
        if line[:500] not in table_lines:
            parsed_rows.append(_parse_line(line))

    warnings: list[str] = []
    if not section_found:
        warnings.append(
            'Section "פירוט תנועות" not found — parser used date-first fallback line detection.'
        )
    if not parsed_rows:
        warnings.append("No transaction rows detected. Verify this is an Excellence/Xnes statement PDF.")
    unknown_count = sum(1 for r in parsed_rows if r.normalized_type == "UNKNOWN")
    if unknown_count:
        warnings.append(f"{unknown_count} row(s) classified as UNKNOWN and need manual review.")

    debug_rows = [
        {
            "line": row.source_line,
            "normalized_type": row.normalized_type,
            "raw_action": row.raw_action,
            "classification_reason": row.classification_reason,
            "regex_matches": row.regex_matches,
        }
        for row in parsed_rows
    ]

    return {
        "success": True,
        "error": None,
        "rows": [r.to_dict() for r in parsed_rows],
        "summary": _summary(parsed_rows),
        "warnings": warnings,
        "section_found": section_found,
        "detection_method": detection_method,
        "detected_transaction_lines": lines,
        "text_preview": full_text[:4000],
        "debug": {
            "pages": len(pages),
            "tables_detected": len(tables),
            "detected_transaction_lines": lines,
            "classification": debug_rows,
        },
    }
