"""
In-memory import session models for broker-import preview.

These objects sit between parser output and a future database import path.
They do not write to the database and do not call portfolio calculations.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any
from uuid import uuid4


@dataclass
class ManualReview:
    id: str
    severity: str
    category: str
    title: str
    description: str
    affected_transaction: str | None
    recommended_action: str
    resolved: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CostBasisRequest:
    transaction_id: str
    security_id: str | None
    security_name: str | None
    quantity: float | None
    currency: str | None
    requires_cost_basis: bool = True
    requires_purchase_date: bool = True
    status: str = "PENDING"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ValidationResult:
    rule: str
    status: str
    message: str
    severity: str
    affected_rows: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DryRunResult:
    would_insert: list[dict[str, Any]] = field(default_factory=list)
    skipped: list[dict[str, Any]] = field(default_factory=list)
    manual_review_blockers: list[dict[str, Any]] = field(default_factory=list)
    estimated_insert_count: int = 0
    estimated_updates: int = 0
    estimated_duplicates: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ImportSession:
    session_id: str
    created_at: str
    broker: str
    broker_account: str | None
    uploaded_files: list[dict[str, Any]]
    parser_version: str
    summary: dict[str, Any]
    transactions: list[dict[str, Any]]
    manual_review_items: list[ManualReview] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    cost_basis_requests: list[CostBasisRequest] = field(default_factory=list)
    validation_results: list[ValidationResult] = field(default_factory=list)
    analysis: dict[str, Any] = field(default_factory=dict)
    reconciliation: dict[str, Any] = field(default_factory=dict)
    dry_run: DryRunResult | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["manual_review_items"] = [
            item.to_dict() for item in self.manual_review_items
        ]
        payload["cost_basis_requests"] = [
            item.to_dict() for item in self.cost_basis_requests
        ]
        payload["validation_results"] = [
            item.to_dict() for item in self.validation_results
        ]
        payload["dry_run"] = self.dry_run.to_dict() if self.dry_run else {}
        return payload


def create_session_id() -> str:
    return f"import-{uuid4().hex[:12]}"


def current_session_timestamp() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"

