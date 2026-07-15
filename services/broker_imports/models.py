"""
Shared broker import models.

These models describe parser output only. They do not write to the database.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class BrokerTransaction:
    broker: str = ""
    broker_account: str | None = None
    trade_date: str | None = None
    value_date: str | None = None
    security_id: str | None = None
    ticker: str | None = None
    security_name: str | None = None
    raw_action: str = ""
    normalized_type: str = "UNKNOWN"
    quantity: float | None = None
    execution_price: float | None = None
    amount: float | None = None
    fee: float | None = None
    tax: float | None = None
    currency: str | None = None
    fx_rate: float | None = None
    cash_delta: float | None = None
    holdings_delta: str | None = None
    cash_balance_after: float | None = None
    confidence: str = "low"
    fingerprint: str | None = None
    notes: str = ""
    source_file: str = ""
    source_row: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_mapping(
        cls,
        data: dict[str, Any],
        *,
        broker: str = "",
        extra: dict[str, Any] | None = None,
    ) -> "BrokerTransaction":
        trade_date = data.get("trade_date") or data.get("date")
        value_date = data.get("value_date")
        normalized = {
            "broker": data.get("broker") or broker,
            "broker_account": data.get("broker_account"),
            "trade_date": trade_date,
            "value_date": value_date,
            "security_id": data.get("security_id"),
            "ticker": data.get("ticker"),
            "security_name": data.get("security_name"),
            "raw_action": data.get("raw_action", ""),
            "normalized_type": data.get("normalized_type", "UNKNOWN"),
            "quantity": data.get("quantity"),
            "execution_price": data.get("execution_price"),
            "amount": data.get("amount"),
            "fee": data.get("fee"),
            "tax": data.get("tax"),
            "currency": data.get("currency"),
            "fx_rate": data.get("fx_rate"),
            "cash_delta": data.get("cash_delta"),
            "holdings_delta": data.get("holdings_delta"),
            "cash_balance_after": data.get("cash_balance_after"),
            "confidence": data.get("confidence", "low"),
            "fingerprint": data.get("fingerprint"),
            "notes": data.get("notes", ""),
            "source_file": data.get("source_file", ""),
            "source_row": data.get("source_row"),
            "extra": extra or {},
        }
        return cls(**normalized)

    def to_dict(self, *, include_legacy_aliases: bool = True) -> dict[str, Any]:
        payload = asdict(self)
        extra = payload.pop("extra", {})
        payload.update(extra)

        if include_legacy_aliases:
            payload.setdefault("date", self.trade_date)

        return payload
