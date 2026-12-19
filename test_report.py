import datetime as dt

from pipeline import IntakePipeline
from report import build_report

TEXT = """INVOICE
Nile Office Supplies
Date: 02/11/2026
Currency: EGP
A4 paper ream 60.00
Subtotal 60.00
TOTAL 60.00 EGP
"""


def test_report_counts_routes(tmp_path):
    vendors = tmp_path / "vendors.csv"
    vendors.write_text("vendor\nNile Office Supplies\n")
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "a.png").write_bytes(b"a")
    (inbox / "b.png").write_bytes(b"b")
    out = tmp_path / "state"
    pipeline = IntakePipeline(out_dir=out, vendors_path=vendors, today=dt.date(2026, 12, 16),
                              reader=lambda path: TEXT if path.name == "a.png" else "nothing useful")
    for path in sorted(inbox.iterdir()):
        pipeline.process(path)
    report = build_report(out)
    assert report["documents"] == 2
    assert report["posted"] == 1
    assert report["queued"] == 1
    assert report["auto_approved_pct"] == 50.0
