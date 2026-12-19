"""The intake pipeline: read, classify, extract, validate, route, log.

Three properties matter more than the parsing quality here:

- **Idempotency.** The document id is a hash of the file bytes. If the same file
  shows up twice, the second run is skipped, so a crash and restart cannot post the
  same invoice into the ledger twice.
- **Retries with backoff.** Reading a file can fail for transient reasons (a scan
  still being written, a locked file). Those are retried a few times with a growing
  delay; a parse problem is not retried because it will fail again.
- **An audit trail.** Every decision, including the rule that rejected a document,
  is written as one JSON line so a human can answer "why did this go to review?".
"""

from __future__ import annotations

import csv
import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable

import config
from audit import write_event
from classify import classify
from extract import Extracted, TransientExtractionError, extract_fields, read_document
from ledger import LEDGER_FIELDS, REVIEW_FIELDS, append_row
from rules import RuleResult, run_all


@dataclass
class Result:
    doc_id: str
    file: str
    status: str  # posted | queued | duplicate | error
    doc_type: str = ""
    confidence: float = 0.0
    reasons: list[str] = field(default_factory=list)
    attempts: int = 1
    duration_ms: float = 0.0
    extracted: dict = field(default_factory=dict)


def with_retries(fn: Callable[[], str], attempts: int = 3, backoff: float = 0.2) -> tuple[str, int]:
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            return fn(), attempt
        except TransientExtractionError as exc:
            last_error = exc
            if attempt == attempts:
                break
            time.sleep(backoff * (2 ** (attempt - 1)))
    raise last_error if last_error else RuntimeError("retries exhausted")


def file_id(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(Path(path).read_bytes())
    return digest.hexdigest()[:16]


def load_vendors(path: Path) -> set[str]:
    if not path.exists():
        return set()
    with path.open(newline="", encoding="utf-8") as handle:
        return {row["vendor"].strip().lower() for row in csv.DictReader(handle) if row.get("vendor")}


class IntakePipeline:
    def __init__(
        self,
        out_dir: Path = config.OUT_DIR,
        vendors_path: Path = config.VENDORS,
        max_attempts: int = config.MAX_ATTEMPTS,
        backoff: float = config.BACKOFF_SECONDS,
        today: date | None = None,
        reader: Callable[[Path], str] | None = None,
    ) -> None:
        self.out_dir = Path(out_dir)
        self.ledger = self.out_dir / "ledger.csv"
        self.review = self.out_dir / "review_queue.csv"
        self.audit = self.out_dir / "audit.jsonl"
        self.state_path = self.out_dir / "processed.json"
        self.vendors = load_vendors(Path(vendors_path))
        self.max_attempts = max_attempts
        self.backoff = backoff
        self.today = today
        self.reader = reader or (lambda path: read_document(path, lang=config.OCR_LANG))
        self.state: dict[str, dict] = json.loads(self.state_path.read_text()) if self.state_path.exists() else {}

    def _save_state(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(self.state, indent=2), encoding="utf-8")

    def process(self, path: Path) -> Result:
        path = Path(path)
        started = time.perf_counter()
        doc_id = file_id(path)
        if doc_id in self.state:
            result = Result(doc_id=doc_id, file=path.name, status="duplicate",
                            duration_ms=(time.perf_counter() - started) * 1000)
            write_event(self.audit, {"doc_id": doc_id, "file": path.name, "event": "skipped_duplicate",
                                     "previous_status": self.state[doc_id].get("status")})
            return result

        try:
            text, attempts = with_retries(
                lambda: self.reader(path), attempts=self.max_attempts, backoff=self.backoff
            )
        except Exception as exc:  # noqa: BLE001 - record and move on, never crash the loop
            result = Result(doc_id=doc_id, file=path.name, status="error", reasons=[str(exc)],
                            attempts=self.max_attempts,
                            duration_ms=(time.perf_counter() - started) * 1000)
            self.state[doc_id] = {"status": "error", "file": path.name, "reasons": result.reasons}
            self._save_state()
            write_event(self.audit, {"doc_id": doc_id, "file": path.name, "event": "error",
                                     "reason": str(exc), "attempts": self.max_attempts})
            return result

        document = extract_fields(text)
        doc_type, confidence, scores = classify(text)
        checks = run_all(document, self.vendors, self.today)
        failed = [check for check in checks if not check.passed]
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")

        if failed:
            status = "queued"
            append_row(self.review, REVIEW_FIELDS, {
                "doc_id": doc_id, "file": path.name, "doc_type": doc_type,
                "vendor": document.vendor, "date": document.date, "total": document.total,
                "reasons": "; ".join(f"{check.name}: {check.reason}" for check in failed),
                "queued_at": now,
            })
        else:
            status = "posted"
            append_row(self.ledger, LEDGER_FIELDS, {
                "doc_id": doc_id, "file": path.name, "doc_type": doc_type,
                "vendor": document.vendor, "date": document.date,
                "currency": document.currency, "total": document.total, "posted_at": now,
            })

        duration_ms = (time.perf_counter() - started) * 1000
        self.state[doc_id] = {"status": status, "file": path.name, "doc_type": doc_type,
                              "duration_ms": round(duration_ms, 1)}
        self._save_state()
        write_event(self.audit, {
            "doc_id": doc_id, "file": path.name, "event": status, "doc_type": doc_type,
            "confidence": confidence, "scores": scores, "attempts": attempts,
            "duration_ms": round(duration_ms, 1),
            "rules": {check.name: ("pass" if check.passed else check.reason) for check in checks},
            "extracted": document.to_dict(),
        })
        return Result(doc_id=doc_id, file=path.name, status=status, doc_type=doc_type,
                      confidence=confidence, reasons=[f"{c.name}: {c.reason}" for c in failed],
                      attempts=attempts, duration_ms=round(duration_ms, 1),
                      extracted=document.to_dict())
