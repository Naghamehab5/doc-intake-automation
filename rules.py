"""Business rules. Each rule returns a reason string, or None when it passes."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from extract import Extracted


@dataclass
class RuleResult:
    name: str
    passed: bool
    reason: str = ""


def check_required_fields(doc: Extracted) -> RuleResult:
    missing = [name for name in ("vendor", "date", "total") if getattr(doc, name) in (None, "")]
    return RuleResult("required_fields", not missing, f"missing {', '.join(missing)}" if missing else "")


def check_total_reconciles(doc: Extracted) -> RuleResult:
    """Line items must add up to the subtotal (when there is one) and subtotal plus
    tax must add up to the total. With no subtotal, the items must match the total."""
    if doc.total is None or not doc.line_items:
        return RuleResult("total_reconciles", False, "no line items to reconcile against the total")
    items_sum = round(sum(item["amount"] for item in doc.line_items), 2)
    if doc.subtotal is not None:
        if abs(items_sum - doc.subtotal) > 0.02:
            return RuleResult(
                "total_reconciles", False,
                f"line items sum to {items_sum:.2f}, subtotal says {doc.subtotal:.2f}",
            )
        if doc.tax is not None:
            expected = round(doc.subtotal + doc.tax, 2)
            if abs(expected - doc.total) > 0.02:
                return RuleResult(
                    "total_reconciles", False,
                    f"subtotal plus tax is {expected:.2f}, total says {doc.total:.2f}",
                )
        return RuleResult("total_reconciles", True)
    if abs(items_sum - round(doc.total, 2)) > 0.02:
        return RuleResult(
            "total_reconciles", False, f"line items sum to {items_sum:.2f}, total says {doc.total:.2f}"
        )
    return RuleResult("total_reconciles", True)


def check_date(doc: Extracted, today: dt.date | None = None) -> RuleResult:
    if not doc.date:
        return RuleResult("date_valid", False, "no date")
    today = today or dt.date.today()
    try:
        parsed = dt.date.fromisoformat(doc.date)
    except ValueError:
        return RuleResult("date_valid", False, f"unreadable date {doc.date}")
    if parsed > today:
        return RuleResult("date_valid", False, f"date {doc.date} is in the future")
    if parsed < dt.date(2000, 1, 1):
        return RuleResult("date_valid", False, f"date {doc.date} is implausibly old")
    return RuleResult("date_valid", True)


def check_vendor_known(doc: Extracted, known_vendors: set[str]) -> RuleResult:
    if not doc.vendor:
        return RuleResult("vendor_known", False, "no vendor")
    if doc.vendor.strip().lower() not in known_vendors:
        return RuleResult("vendor_known", False, f"unknown vendor {doc.vendor!r}")
    return RuleResult("vendor_known", True)


def run_all(doc: Extracted, known_vendors: set[str], today: dt.date | None = None) -> list[RuleResult]:
    return [
        check_required_fields(doc),
        check_total_reconciles(doc),
        check_date(doc, today),
        check_vendor_known(doc, known_vendors),
    ]
