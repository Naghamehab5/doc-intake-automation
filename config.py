"""Paths and settings, overridable with environment variables."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INBOX = Path(os.environ.get("INBOX", ROOT / "inbox"))
OUT_DIR = Path(os.environ.get("OUT_DIR", ROOT / "state"))
LEDGER = OUT_DIR / "ledger.csv"
REVIEW = OUT_DIR / "review_queue.csv"
AUDIT = OUT_DIR / "audit.jsonl"
STATE = OUT_DIR / "processed.json"
VENDORS = Path(os.environ.get("VENDORS", ROOT / "vendors.csv"))

MAX_ATTEMPTS = int(os.environ.get("MAX_ATTEMPTS", "3"))
BACKOFF_SECONDS = float(os.environ.get("BACKOFF_SECONDS", "0.2"))
OCR_LANG = os.environ.get("OCR_LANG", "eng")
