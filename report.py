"""CLI report over the state, ledger, review queue and audit log."""

from __future__ import annotations

import statistics
from collections import Counter
from pathlib import Path

from audit import read_events
from ledger import read_rows


def build_report(out_dir: Path) -> dict:
    out_dir = Path(out_dir)
    state_path = out_dir / "processed.json"
    import json

    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    events = read_events(out_dir / "audit.jsonl")
    ledger = read_rows(out_dir / "ledger.csv")
    review = read_rows(out_dir / "review_queue.csv")

    statuses = Counter(entry.get("status") for entry in state.values())
    durations = [entry["duration_ms"] for entry in state.values() if "duration_ms" in entry]
    reason_counts: Counter = Counter()
    for row in review:
        for reason in (row.get("reasons") or "").split("; "):
            if reason:
                reason_counts[reason.split(":")[0]] += 1
    posted_total = sum(float(row["total"]) for row in ledger if row.get("total"))

    return {
        "documents": len(state),
        "posted": statuses.get("posted", 0),
        "queued": statuses.get("queued", 0),
        "duplicates": sum(1 for event in events if event.get("event") == "skipped_duplicate"),
        "errors": statuses.get("error", 0),
        "auto_approved_pct": round(100 * statuses.get("posted", 0) / max(1, len(state)), 1),
        "mean_ms": round(statistics.mean(durations), 1) if durations else 0.0,
        "median_ms": round(statistics.median(durations), 1) if durations else 0.0,
        "p95_ms": round(sorted(durations)[max(0, int(0.95 * len(durations)) - 1)], 1) if durations else 0.0,
        "posted_value": round(posted_total, 2),
        "failure_reasons": dict(reason_counts.most_common()),
        "types": dict(Counter(row.get("doc_type") for row in ledger + review)),
    }


def print_report(out_dir: Path) -> None:
    report = build_report(out_dir)
    print(f"{'documents processed':<24}{report['documents']}")
    print(f"{'posted to ledger':<24}{report['posted']}  ({report['auto_approved_pct']}%)")
    print(f"{'sent to review':<24}{report['queued']}")
    print(f"{'duplicates skipped':<24}{report['duplicates']}")
    print(f"{'errors':<24}{report['errors']}")
    print(f"{'mean / median / p95':<24}{report['mean_ms']} / {report['median_ms']} / {report['p95_ms']} ms per document")
    print(f"{'posted value':<24}{report['posted_value']}")
    print(f"{'document types':<24}{report['types']}")
    if report["failure_reasons"]:
        print("failure reasons:")
        for reason, count in report["failure_reasons"].items():
            print(f"  {reason:<22}{count}")
