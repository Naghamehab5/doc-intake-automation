import datetime as dt

from extract import Extracted
from rules import check_date, check_required_fields, check_total_reconciles, check_vendor_known, run_all

KNOWN = {"nile office supplies"}


def good_doc():
    return Extracted(
        vendor="Nile Office Supplies",
        date="2026-11-02",
        total=114.0,
        subtotal=100.0,
        tax=14.0,
        line_items=[{"description": "paper", "amount": 60.0}, {"description": "pens", "amount": 40.0}],
    )


def test_clean_document_passes_every_rule():
    checks = run_all(good_doc(), KNOWN, today=dt.date(2026, 12, 16))
    assert all(check.passed for check in checks), [c.reason for c in checks]


def test_total_mismatch_is_caught():
    doc = good_doc()
    doc.total = 999.0
    result = check_total_reconciles(doc)
    assert not result.passed
    assert "subtotal plus tax" in result.reason


def test_items_must_match_subtotal():
    doc = good_doc()
    doc.line_items[0]["amount"] = 10.0
    assert not check_total_reconciles(doc).passed


def test_future_date_is_rejected():
    doc = good_doc()
    doc.date = "2027-01-01"
    assert not check_date(doc, today=dt.date(2026, 12, 16)).passed


def test_unknown_vendor_is_rejected():
    doc = good_doc()
    doc.vendor = "Sunrise Trading LLC"
    assert not check_vendor_known(doc, KNOWN).passed


def test_missing_fields_are_named():
    doc = Extracted()
    result = check_required_fields(doc)
    assert not result.passed
    assert "vendor" in result.reason and "total" in result.reason
