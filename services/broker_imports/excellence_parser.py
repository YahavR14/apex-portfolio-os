"""
Excellence / Xnes (Phoenix) monthly statement PDF parser.

Preview-only: extracts and classifies rows from Hebrew broker statements.
The parser is intentionally layout-tolerant because Hebrew PDF extraction is
often inconsistent across statement versions.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from typing import Any

from services.broker_imports.models import BrokerTransaction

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
NUMBER_PATTERN = re.compile(r"(?<![\w./])-?\d{1,3}(?:,\d{3})*(?:\.\d+)?-?(?![\w/])|(?<![\w./])-?\d+(?:\.\d+)?-?(?![\w/])")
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
    "POSITION_TRANSFER_IN",
    "POSITION_TRANSFER_OUT",
    "CASH_TRANSFER_IN",
    "CASH_TRANSFER_OUT",
    "UNKNOWN",
)

HOLDINGS_TYPES = frozenset({
    "BUY",
    "SELL",
    "POSITION_TRANSFER_IN",
    "POSITION_TRANSFER_OUT",
})
CASH_LEDGER_TYPES = frozenset({
    "DEPOSIT",
    "WITHDRAWAL",
    "FEE",
    "TAX",
    "INTEREST",
    "BENEFIT",
    "FX_CONVERSION",
    "CASH_ADJUSTMENT",
    "CASH_TRANSFER_IN",
    "CASH_TRANSFER_OUT",
})

ACTION_PATTERNS: tuple[tuple[str, str, str], ...] = (
    ("FX_CONVERSION", r"חיוב\s+במט[\"״׳']?ח|זיכוי\s+במט[\"״׳']?ח|דולר\s+ארה[\"״׳']?ב|דולר\s+ארהב", "fx action"),
    ("BUY", r"ק\s*/\s*חו[\"״׳']?ל|ק\s*/\s*רציף|ק\s*/\s*טרום|םורט\s*/\s*ק|קניה|קנייה", "buy action"),
    ("SELL", r"מ\s*/\s*חו[\"״׳']?ל|מכירה", "sell action"),
    ("DEPOSIT", r"הפקדה(?:\s+לבנק)?", "deposit action"),
    ("WITHDRAWAL", r"העברה", "transfer action, direction inferred from amount"),
    ("FEE", r"מש\s*/\s*עמל|עמלה", "fee action"),
    ("TAX", r"מס(?:\s+עתידי|\s+לשלם|\s+ששולם)?", "tax action"),
    ("INTEREST", r"ריבית", "interest action"),
    ("BENEFIT", r"הטבה", "benefit action"),
    ("CASH_ADJUSTMENT", r"תיקון|יתרה|החזר", "cash adjustment action"),
)

RAW_ACTION_PATTERNS = (
    r"ק\s*/\s*חו[\"״׳']?ל|ל[\"״׳']?וח\s*/\s*ק|ק\s*/\s*רציף|ףיצר\s*/\s*ק|ק\s*/\s*טרום|םורט\s*/\s*ק|קניה|קנייה|הינק",
    r"מ\s*/\s*חו[\"״׳']?ל|ל[\"״׳']?וח\s*/\s*מ|מכירה|הריכמ",
    r"הפקדה|הדקפה|העברה|הרבעה",
    r"מש\s*/\s*עמל|למע\s*/\s*שמ|עמלה|הלמע",
    r"מס",
    r"ריבית|תיביר",
    r"חיוב\s+במט[\"״׳']?ח|ח[\"״׳']?טמב\s+בויח|זיכוי\s+במט[\"״׳']?ח|ח[\"״׳']?טמב\s+יוכיז|דולר\s+ארה[\"״׳']?ב|ב[\"״׳']?הרא\s+רלוד|דולר\s+ארהב",
    r"הטבה|הבטה",
    r"תיקון|ןוקית|יתרה|הרתי|החזר|רזחה",
)

NON_TRANSACTION_HINTS = (
    "לתאריך",
    "ךיראתל",
    "עד",
    "דע",
    "מתאריך",
    "ךיראתמ",
)

TAX_SECURITY_MARKERS = (
    "מס עתידי",
    "ידיתע סמ",
    "מס לשלם",
    "םלשל סמ",
    "מס ששולם",
    "םלושש סמ",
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
    normalized_line_for_classification: str = ""
    regex_matches: dict[str, Any] = field(default_factory=dict)
    source_line: str = ""

    # Backward-compatible preview fields used by the first importer UI.
    holdings_impact: str = "—"
    cash_impact: str = "—"
    fees_impact: str = "—"
    taxes_impact: str = "—"
    balance_note: str = "—"

    def to_dict(self) -> dict[str, Any]:
        extra = {
            "date": self.date,
            "action_type_raw": self.action_type_raw,
            "classification_reason": self.classification_reason,
            "normalized_line_for_classification": self.normalized_line_for_classification,
            "regex_matches": self.regex_matches,
            "source_line": self.source_line,
            "holdings_impact": self.holdings_impact,
            "cash_impact": self.cash_impact,
            "fees_impact": self.fees_impact,
            "taxes_impact": self.taxes_impact,
            "balance_note": self.balance_note,
        }
        transaction = BrokerTransaction.from_mapping(
            {
                "broker": "Excellence / Xnes",
                "trade_date": self.date,
                "value_date": self.value_date,
                "security_id": self.security_id,
                "security_name": self.security_name,
                "raw_action": self.raw_action,
                "normalized_type": self.normalized_type,
                "quantity": self.quantity,
                "execution_price": self.execution_price,
                "amount": self.amount,
                "fee": self.fee,
                "tax": self.tax,
                "cash_delta": self.cash_delta,
                "holdings_delta": self.holdings_delta,
                "cash_balance_after": self.cash_balance_after,
                "confidence": self.confidence,
                "notes": self.notes,
                "source_file": self.source_file,
            },
            broker="Excellence / Xnes",
            extra=extra,
        )
        return transaction.to_dict()


def _parse_number(text: str | None) -> float | None:
    if text is None:
        return None
    raw = str(text).strip()
    trailing_minus = raw.endswith("-")
    cleaned = (
        raw
        .replace(",", "")
        .replace("₪", "")
        .replace("$", "")
        .replace("|", "")
    )
    if trailing_minus:
        cleaned = "-" + cleaned[:-1]
    if not cleaned or cleaned in {"-", "—", "N/A"}:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _clean_line(line: str) -> str:
    cleaned = str(line or "")
    cleaned = cleaned.replace("\u200f", "").replace("\u200e", "")
    cleaned = cleaned.replace("'", "׳")
    cleaned = cleaned.replace("״", '"')
    return re.sub(r"\s+", " ", cleaned).strip()


def _reverse_hebrew_token(token: str) -> str:
    if not HEBREW_PATTERN.search(token):
        return token
    return token[::-1]


def _normalize_line_for_classification(line: str) -> str:
    """
    Keep the extracted line untouched for display, but build a search string that
    also contains common pdfplumber RTL variants where Hebrew tokens are reversed.
    """
    cleaned = _clean_line(line)
    tokens = cleaned.split()
    reversed_tokens = [_reverse_hebrew_token(token) for token in tokens]
    reversed_words = " ".join(reversed_tokens)
    reversed_word_order = " ".join(reversed(reversed_tokens))
    compact = cleaned.replace(" ", "")
    reversed_compact = reversed_words.replace(" ", "")
    return " | ".join(dict.fromkeys([
        cleaned,
        reversed_words,
        reversed_word_order,
        compact,
        reversed_compact,
    ]))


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


def _extract_table_diagnostics(pdf_bytes: bytes) -> list[dict[str, Any]]:
    if pdfplumber is None:
        return []

    diagnostics: list[dict[str, Any]] = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as tables_pdf:
        for page_index, page in enumerate(tables_pdf.pages, start=1):
            page_tables = page.extract_tables() or []
            table_items: list[dict[str, Any]] = []
            for table_index, table in enumerate(page_tables, start=1):
                rows = table or []
                column_count = max((len(row or []) for row in rows), default=0)
                preview_rows = [
                    [_clean_line(str(cell or "")) for cell in (row or [])]
                    for row in rows[:5]
                ]
                table_items.append({
                    "table_index": table_index,
                    "row_count": len(rows),
                    "column_count": column_count,
                    "preview_rows": preview_rows,
                })
            diagnostics.append({
                "page": page_index,
                "table_count": len(page_tables),
                "tables": table_items,
            })
    return diagnostics


def _contains_transaction_section_marker(line: str) -> bool:
    search_text = _normalize_line_for_classification(line)
    compact = search_text.replace(" ", "")
    if any(marker in search_text for marker in TRANSACTION_SECTION_MARKERS):
        return True
    return (
        ("פירוט" in search_text and "תנוע" in search_text)
        or ("פירוט" in compact and "תנוע" in compact)
    )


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
    classification_line = _normalize_line_for_classification(cleaned)
    if len(cleaned) < 8:
        return False
    if not DATE_AT_START_PATTERN.search(cleaned):
        return False

    noise = ("סה\"כ", "סיכום", "יתרה לפתיחה", "יתרה לסגירה", "דף ", "עמוד ")
    if any(n in classification_line for n in noise):
        return False
    if any(hint in classification_line for hint in NON_TRANSACTION_HINTS):
        return False

    action_match = _find_action_match(classification_line)
    has_action = bool(action_match["raw_action"])
    number_count = len(_extract_financial_numbers(cleaned, None))
    return has_action or number_count >= 2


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
    cleaned = _normalize_line_for_classification(line)
    for normalized_type, pattern, reason in ACTION_PATTERNS:
        match = re.search(pattern, cleaned)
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


def _find_original_action_raw(line: str) -> str:
    cleaned = _clean_line(line)
    for pattern in RAW_ACTION_PATTERNS:
        match = re.search(pattern, cleaned)
        if match:
            return match.group(0)
    return ""


def _extract_action_raw(line: str) -> str:
    return _find_action_match(line)["raw_action"]


def _candidate_line_diagnostics(line: str) -> dict[str, Any]:
    cleaned = _clean_line(line)
    classification_line = _normalize_line_for_classification(cleaned)
    dates = DATE_PATTERN.findall(cleaned)
    date_first_match = bool(DATE_AT_START_PATTERN.search(cleaned))
    action_match = _find_action_match(classification_line)
    action_raw = _find_original_action_raw(cleaned) or action_match["raw_action"]
    security_id = _extract_security_id(
        cleaned,
        action_raw,
        action_match["normalized_type"],
    )
    numbers = _extract_financial_numbers(cleaned, security_id)
    parsed = _parse_line(cleaned)

    return {
        "line": cleaned,
        "normalized_line_for_classification": classification_line,
        "date_first_match": date_first_match,
        "detected_date": dates[0] if dates else None,
        "detected_security_id": security_id,
        "detected_action_keyword": action_raw or None,
        "action_pattern": action_match["pattern"],
        "numeric_values": numbers,
        "current_normalized_type": parsed.normalized_type,
        "classification_reason": parsed.classification_reason,
    }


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
            return "CASH_TRANSFER_OUT", "medium", "Cash transfer with negative amount"
        if amount is not None and amount > 0:
            return "CASH_TRANSFER_IN", "medium", "Cash transfer with positive amount"
        return "UNKNOWN", "low", "Transfer direction unclear from amount"

    if normalized_type == "FX_CONVERSION":
        return normalized_type, "medium", "FX-related movement; verify currency legs"

    if normalized_type == "CASH_ADJUSTMENT":
        return normalized_type, "low", "Manual or adjustment entry; review carefully"

    return normalized_type, "high", match["reason"]


def _extract_security_id(
    line: str,
    action_raw: str = "",
    normalized_type: str | None = None,
) -> str | None:
    if normalized_type and normalized_type not in HOLDINGS_TYPES:
        return None

    scrubbed = DATE_PATTERN.sub(" ", line)
    scrubbed = TIME_PATTERN.sub(" ", scrubbed)
    scrubbed = re.sub(r"\b(?:USD|ILS|NIS)\b", " ", scrubbed)

    numeric_matches = SECURITY_NUMBER_PATTERN.findall(scrubbed)
    if numeric_matches:
        return numeric_matches[-1]

    ticker_match = US_TICKER_PATTERN.search(scrubbed)
    if ticker_match:
        token = ticker_match.group(0)
        if token not in {"USD", "ILS", "NIS"}:
            return token
    return None


def _extract_table_security_name(line: str, security_id: str | None) -> str | None:
    if not security_id or "|" not in line:
        return None

    cells = [_clean_line(cell) for cell in line.split("|")]
    for index, cell in enumerate(cells):
        if cell == security_id and index > 0:
            candidate = cells[index - 1]
            if candidate and candidate != security_id:
                return candidate
    return None


def _extract_security_name(line: str, action_raw: str, security_id: str | None) -> str | None:
    table_name = _extract_table_security_name(line, security_id)
    if table_name:
        return table_name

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


def _contains_tax_security_name(*values: str | None) -> bool:
    search_text = " | ".join(
        _normalize_line_for_classification(value)
        for value in values
        if value
    )
    compact = search_text.replace(" ", "")
    return any(
        marker in search_text or marker.replace(" ", "") in compact
        for marker in TAX_SECURITY_MARKERS
    )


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
    Map Excellence/Xnes RTL-extracted numeric columns.

    Real rows are extracted left-to-right as:
    cash_balance_after, tax, fee, amount, execution_price, quantity.
    Shorter/older extraction shapes retain conservative fallback behavior.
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

    if len(numbers) >= 6:
        result["cash_balance_after"] = numbers[0]
        result["tax"] = numbers[1]
        result["fee"] = numbers[2]
        result["amount"] = numbers[3]
        result["execution_price"] = numbers[4]
        result["quantity"] = abs(numbers[5])
        return result

    if len(numbers) >= 1:
        result["cash_balance_after"] = numbers[0]

    if normalized_type in HOLDINGS_TYPES:
        if len(numbers) >= 1:
            result["quantity"] = abs(numbers[-1])
        if len(numbers) >= 2:
            result["execution_price"] = numbers[-2]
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


def _is_zero_amount(value: float | None) -> bool:
    return value is not None and abs(value) < 0.005


def _is_security_deposit_transfer_candidate(
    normalized_type: str,
    security_id: str | None,
    numeric: dict[str, float | None],
) -> bool:
    return (
        normalized_type == "DEPOSIT"
        and numeric.get("quantity") is not None
        and numeric.get("quantity", 0) > 0
        and _is_zero_amount(numeric.get("amount"))
        and numeric.get("execution_price") is not None
        and numeric.get("execution_price", 0) > 0
    )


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
        row.cash_delta = (amt - abs(fee) - abs(tax)) if amt is not None else None
    elif ntype == "SELL":
        row.holdings_delta = f"-{qty:g} {label}".strip() if qty else "Review quantity"
        row.holdings_impact = row.holdings_delta
        row.cash_delta = (amt - abs(fee) - abs(tax)) if amt is not None else None
    elif ntype in CASH_LEDGER_TYPES:
        row.holdings_delta = "—"
        row.holdings_impact = "—"
        row.cash_delta = amt
    elif ntype == "POSITION_TRANSFER_IN":
        row.holdings_delta = f"+{qty:g} {label}".strip() if qty else "Review quantity"
        row.holdings_impact = row.holdings_delta
        row.cash_delta = 0.0
    elif ntype == "POSITION_TRANSFER_OUT":
        row.holdings_delta = f"-{qty:g} {label}".strip() if qty else "Review quantity"
        row.holdings_impact = row.holdings_delta
        row.cash_delta = 0.0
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
    raw_line = str(line or "").strip()
    cleaned = _clean_line(line)
    classification_line = _normalize_line_for_classification(cleaned)
    dates = DATE_PATTERN.findall(cleaned)
    date = dates[-1] if dates else None
    value_date = dates[0] if dates else None

    action_match = _find_action_match(classification_line)
    action_raw = _find_original_action_raw(cleaned) or action_match["raw_action"]
    tentative_type = action_match["normalized_type"]
    security_id = _extract_security_id(cleaned, action_raw, tentative_type)
    numbers = _extract_financial_numbers(cleaned, security_id)
    numeric = _assign_numeric_fields(cleaned, tentative_type, numbers)
    if _is_security_deposit_transfer_candidate(tentative_type, security_id, numeric):
        if not security_id:
            security_id = _extract_security_id(cleaned, action_raw, "BUY")
        if security_id:
            numbers = _extract_financial_numbers(cleaned, security_id)
            numeric = _assign_numeric_fields(cleaned, tentative_type, numbers)
            tentative_type = "POSITION_TRANSFER_IN"
    elif _is_security_deposit_transfer_candidate(tentative_type, None, numeric):
        security_id = _extract_security_id(cleaned, action_raw, "BUY")
        if security_id:
            numbers = _extract_financial_numbers(cleaned, security_id)
            numeric = _assign_numeric_fields(cleaned, tentative_type, numbers)
            tentative_type = "POSITION_TRANSFER_IN"

    amount_guess = numeric["amount"]
    normalized_type, confidence, norm_notes = normalize_action(action_raw, classification_line, amount_guess)
    security_name = _extract_security_name(cleaned, action_raw, security_id)

    notes_parts = []
    if norm_notes:
        notes_parts.append(norm_notes)
    tax_security_override = _contains_tax_security_name(security_name, cleaned, classification_line)
    if tax_security_override:
        normalized_type = "TAX"
        confidence = "high" if numeric["amount"] is not None else "medium"
        notes_parts.append("Tax security name detected")
    if tentative_type == "POSITION_TRANSFER_IN" and normalized_type == "DEPOSIT":
        normalized_type = "POSITION_TRANSFER_IN"
        confidence = "medium"
        notes_parts.append(
            "Transferred securities detected: security deposit with quantity and zero cash amount"
        )
    if (
        normalized_type in {"BUY", "SELL"}
        and numeric["quantity"] is not None
        and _is_zero_amount(numeric["amount"])
    ):
        normalized_type = (
            "POSITION_TRANSFER_IN"
            if normalized_type == "BUY"
            else "POSITION_TRANSFER_OUT"
        )
        confidence = "medium"
        notes_parts.append(
            "Transferred securities detected: holdings movement with zero cash amount"
        )
    if not security_id and normalized_type in HOLDINGS_TYPES:
        notes_parts.append("Security ID not detected")
        confidence = "low" if confidence == "high" else confidence
    if normalized_type == "UNKNOWN":
        notes_parts.append("Manual review required")
    if normalized_type in {"BUY", "SELL"} and _is_zero_amount(numeric["amount"]):
        notes_parts.append(
            "Amount is zero while holdings quantity is present; verify FX-linked or foreign security movement"
        )
    classification_reason = (
        "Position transfer inferred from holdings quantity with zero cash amount"
        if normalized_type in {"POSITION_TRANSFER_IN", "POSITION_TRANSFER_OUT"}
        else (
            "Tax security name override"
            if tax_security_override
            else (
                action_match["reason"]
                if normalized_type != "UNKNOWN"
                else "No supported action pattern matched"
            )
        )
    )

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
        classification_reason=classification_reason,
        normalized_line_for_classification=classification_line,
        regex_matches={
            "date": dates,
            "action_pattern": action_match["pattern"],
            "action_match": action_raw,
            "security_id": security_id,
            "numbers": numbers,
            "normalized_line_for_classification": classification_line,
        },
        source_line=(raw_line or cleaned)[:500],
    )
    _compute_impacts(row)
    return row


def _parse_table_rows(tables: list[list[list[str | None]]]) -> list[ParsedStatementRow]:
    rows: list[ParsedStatementRow] = []
    for table in tables:
        if len(table) < 2:
            continue
        header = _clean_line(" ".join(str(c or "") for c in table[0]))
        header_for_classification = _normalize_line_for_classification(header)
        if (
            "תנוע" not in header_for_classification
            and "פירוט" not in header_for_classification
            and "תאריך" not in header_for_classification
        ):
            continue

        for raw_row in table[1:]:
            cells = [_clean_line(str(c or "")) for c in raw_row]
            if not any(cells):
                continue
            line = " | ".join(c for c in cells if c)
            if _looks_like_transaction_line(line):
                rows.append(_parse_line(line))
    return rows


def _canonical_number(value: float | None) -> float | None:
    if value is None:
        return None
    return round(float(value), 6)


def _canonical_transaction_key(row: ParsedStatementRow) -> tuple[Any, ...]:
    return (
        row.date or "",
        row.value_date or "",
        row.security_id or "",
        row.normalized_type or "",
        _canonical_number(row.quantity),
        _canonical_number(row.amount),
        _canonical_number(row.fee),
        _canonical_number(row.tax),
        _canonical_number(row.cash_balance_after),
    )


def _dedupe_parsed_rows(rows: list[ParsedStatementRow]) -> list[ParsedStatementRow]:
    unique_rows: list[ParsedStatementRow] = []
    seen: set[tuple[Any, ...]] = set()
    for row in rows:
        key = _canonical_transaction_key(row)
        if key in seen:
            continue
        seen.add(key)
        unique_rows.append(row)
    return unique_rows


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
        "position_transfer_in_count": counts.get("POSITION_TRANSFER_IN", 0),
        "position_transfer_out_count": counts.get("POSITION_TRANSFER_OUT", 0),
        "cash_transfer_in_count": counts.get("CASH_TRANSFER_IN", 0),
        "cash_transfer_out_count": counts.get("CASH_TRANSFER_OUT", 0),
        "unknown_count": counts.get("UNKNOWN", 0),
    }


def _build_extraction_debug(
    full_text: str,
    pages: list[str],
    detected_lines: list[str],
    section_found: bool,
    detection_method: str,
    table_diagnostics: list[dict[str, Any]],
    parsed_rows: list[ParsedStatementRow],
) -> dict[str, Any]:
    raw_lines = full_text.splitlines()
    section_hits = [
        {
            "page": page_index,
            "line_number": line_index,
            "line": _clean_line(line),
            "normalized_line_for_classification": _normalize_line_for_classification(line),
            "exact_marker": any(marker in _normalize_line_for_classification(line) for marker in TRANSACTION_SECTION_MARKERS),
            "fuzzy_marker": _contains_transaction_section_marker(line),
        }
        for page_index, page_text in enumerate(pages, start=1)
        for line_index, line in enumerate(page_text.splitlines(), start=1)
        if _contains_transaction_section_marker(line)
    ]

    regex_diagnostics = [
        _candidate_line_diagnostics(line)
        for line in detected_lines
    ]

    classification_rows = [
        {
            "line": row.source_line,
            "normalized_type": row.normalized_type,
            "raw_action": row.raw_action,
            "classification_reason": row.classification_reason,
            "normalized_line_for_classification": row.normalized_line_for_classification,
            "regex_matches": row.regex_matches,
        }
        for row in parsed_rows
    ]

    return {
        "raw_text": full_text,
        "page_count": len(pages),
        "page_text_lengths": [
            {
                "page": page_index,
                "text_length": len(page_text or ""),
                "line_count": len((page_text or "").splitlines()),
            }
            for page_index, page_text in enumerate(pages, start=1)
        ],
        "first_50_extracted_lines": raw_lines[:50],
        "section_found": section_found,
        "detection_method": detection_method,
        "section_hits": section_hits,
        "detected_transaction_lines": detected_lines,
        "regex_diagnostics": regex_diagnostics,
        "table_diagnostics": table_diagnostics,
        "classification": classification_rows,
    }


def parse_excellence_pdf(pdf_bytes: bytes) -> dict[str, Any]:
    """
    Parse an Excellence/Xnes monthly PDF statement.

    Returns preview payload — no database writes.
    """
    full_text, pages = _extract_pdf_text(pdf_bytes)
    tables = _extract_tables(pdf_bytes)
    table_diagnostics = _extract_table_diagnostics(pdf_bytes)

    if not full_text.strip():
        return {
            "success": False,
            "error": "Could not extract text from PDF. The file may be scanned/image-only.",
            "rows": [],
            "summary": {},
            "warnings": ["No extractable text found."],
            "section_found": False,
            "detected_transaction_lines": [],
            "debug": {
                "raw_text": full_text,
                "page_count": len(pages),
                "page_text_lengths": [
                    {
                        "page": page_index,
                        "text_length": len(page_text or ""),
                        "line_count": len((page_text or "").splitlines()),
                    }
                    for page_index, page_text in enumerate(pages, start=1)
                ],
                "first_50_extracted_lines": [],
                "section_found": False,
                "detection_method": "no_text",
                "section_hits": [],
                "detected_transaction_lines": [],
                "regex_diagnostics": [],
                "table_diagnostics": table_diagnostics,
                "classification": [],
            },
        }

    lines, section_found, detection_method = _find_transaction_lines(full_text, pages)
    parsed_rows: list[ParsedStatementRow] = _parse_table_rows(tables)
    if not parsed_rows:
        parsed_rows = [_parse_line(line) for line in lines]
    parsed_rows = _dedupe_parsed_rows(parsed_rows)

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

    debug_payload = _build_extraction_debug(
        full_text=full_text,
        pages=pages,
        detected_lines=lines,
        section_found=section_found,
        detection_method=detection_method,
        table_diagnostics=table_diagnostics,
        parsed_rows=parsed_rows,
    )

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
            **debug_payload,
            "pages": len(pages),
            "tables_detected": len(tables),
        },
    }
