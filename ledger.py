"""Append-only outputs: the posted ledger and the review queue."""

from __future__ import annotations

import csv
from pathlib import Path

LEDGER_FIELDS = ["doc_id", "file", "doc_type", "vendor", "date", "currency", "total", "posted_at"]
REVIEW_FIELDS = ["doc_id", "file", "doc_type", "vendor", "date", "total", "reasons", "queued_at"]


def append_row(path: Path, fields: list[str], row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists() and path.stat().st_size > 0
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        if not exists:
            writer.writeheader()
        writer.writerow(row)


def read_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))
