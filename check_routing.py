"""Compare the pipeline's routing against the generator's ground truth.

    python check_routing.py --truth ground_truth.json --out state
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from audit import read_events

ROOT = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--truth", default=str(ROOT / "ground_truth.json"))
    parser.add_argument("--out", default=str(ROOT / "state"))
    args = parser.parse_args()

    truth = {row["file"]: row for row in json.loads(Path(args.truth).read_text())}
    events = {event["file"]: event for event in read_events(Path(args.out) / "audit.jsonl")
              if event.get("event") in ("posted", "queued")}

    correct_status = correct_reason = 0
    mistakes = []
    for name, expected in truth.items():
        event = events.get(name)
        if event is None:
            mistakes.append(f"{name}: not processed")
            continue
        if event["event"] == expected["expected_status"]:
            correct_status += 1
        else:
            mistakes.append(f"{name}: routed {event['event']}, expected {expected['expected_status']}")
        if expected["expected_status"] == "posted" or expected["expected_reason"] in event.get("rules", {}):
            correct_reason += 1
        elif event["event"] == "queued":
            mistakes.append(f"{name}: wrong reason {event.get('rules')}")
    total = len(truth)
    print(f"documents            {total}")
    print(f"correct route        {correct_status}/{total}  ({correct_status / total:.1%})")
    print(f"correct reason       {correct_reason}/{total}  ({correct_reason / total:.1%})")
    for line in mistakes[:10]:
        print("  " + line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
