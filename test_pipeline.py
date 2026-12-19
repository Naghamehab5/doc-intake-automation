import datetime as dt
import json

import pytest

from extract import TransientExtractionError
from pipeline import IntakePipeline

INVOICE_TEXT = """INVOICE
Nile Office Supplies
Date: 02/11/2026
Currency: EGP
A4 paper ream 60.00
Ballpoint pen box 40.00
Subtotal 100.00
VAT 14% 14.00
TOTAL 114.00 EGP
"""

BROKEN_TEXT = INVOICE_TEXT.replace("TOTAL 114.00 EGP", "TOTAL 999.00 EGP")


@pytest.fixture
def setup(tmp_path):
    vendors = tmp_path / "vendors.csv"
    vendors.write_text("vendor\nNile Office Supplies\n")
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    out = tmp_path / "state"
    return vendors, inbox, out


def make_pipeline(setup, reader):
    vendors, _, out = setup
    return IntakePipeline(out_dir=out, vendors_path=vendors, today=dt.date(2026, 12, 16), reader=reader)


def test_clean_document_is_posted_and_logged(setup):
    _, inbox, out = setup
    path = inbox / "one.png"
    path.write_bytes(b"fake")
    pipeline = make_pipeline(setup, lambda _: INVOICE_TEXT)
    result = pipeline.process(path)
    assert result.status == "posted"
    assert (out / "ledger.csv").exists()
    events = [json.loads(line) for line in (out / "audit.jsonl").read_text().splitlines()]
    assert events[-1]["event"] == "posted"


def test_broken_total_goes_to_review(setup):
    _, inbox, out = setup
    path = inbox / "two.png"
    path.write_bytes(b"fake2")
    pipeline = make_pipeline(setup, lambda _: BROKEN_TEXT)
    result = pipeline.process(path)
    assert result.status == "queued"
    assert any("total_reconciles" in reason for reason in result.reasons)
    assert (out / "review_queue.csv").exists()


def test_same_file_is_not_posted_twice(setup):
    _, inbox, out = setup
    path = inbox / "three.png"
    path.write_bytes(b"same bytes")
    pipeline = make_pipeline(setup, lambda _: INVOICE_TEXT)
    assert pipeline.process(path).status == "posted"
    second = IntakePipeline(out_dir=out, vendors_path=setup[0], today=dt.date(2026, 12, 16),
                            reader=lambda _: INVOICE_TEXT).process(path)
    assert second.status == "duplicate"
    assert (out / "ledger.csv").read_text().count("doc_id") == 1


def test_transient_errors_are_retried(setup):
    _, inbox, _ = setup
    path = inbox / "four.png"
    path.write_bytes(b"retry")
    calls = {"count": 0}

    def flaky(_):
        calls["count"] += 1
        if calls["count"] < 3:
            raise TransientExtractionError("file still being written")
        return INVOICE_TEXT

    result = make_pipeline(setup, flaky).process(path)
    assert result.status == "posted"
    assert result.attempts == 3


def test_permanent_failure_is_recorded_as_error(setup):
    _, inbox, out = setup
    path = inbox / "five.png"
    path.write_bytes(b"broken")

    def always_fails(_):
        raise TransientExtractionError("unreadable")

    result = make_pipeline(setup, always_fails).process(path)
    assert result.status == "error"
    assert result.attempts == 3
    assert "error" in (out / "audit.jsonl").read_text()
