"""Polling trigger: process files that appear in the inbox folder."""

from __future__ import annotations

import time
from pathlib import Path

from pipeline import IntakePipeline, Result


def process_folder(pipeline: IntakePipeline, inbox: Path, pattern: str = "*") -> list[Result]:
    results = []
    for path in sorted(Path(inbox).glob(pattern)):
        if path.is_file():
            results.append(pipeline.process(path))
    return results


def watch(pipeline: IntakePipeline, inbox: Path, interval: float = 2.0, max_cycles: int | None = None) -> list[Result]:
    """Poll the inbox every `interval` seconds. Already-processed files are skipped
    by the pipeline's idempotency check, so the loop can restart safely."""
    results: list[Result] = []
    cycles = 0
    while True:
        results.extend(process_folder(pipeline, inbox))
        cycles += 1
        if max_cycles is not None and cycles >= max_cycles:
            return results
        time.sleep(interval)
