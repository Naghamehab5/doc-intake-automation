"""Command line entry point.

    python run.py once                 # process everything in inbox/
    python run.py watch --interval 2   # keep polling for new files
    python run.py report               # throughput, routing and failure reasons
"""

from __future__ import annotations

import argparse
import sys

import config
from pipeline import IntakePipeline
from report import print_report
from watcher import process_folder, watch


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["once", "watch", "report"])
    parser.add_argument("--inbox", default=str(config.INBOX))
    parser.add_argument("--out", default=str(config.OUT_DIR))
    parser.add_argument("--interval", type=float, default=2.0)
    parser.add_argument("--max-cycles", type=int, default=None)
    args = parser.parse_args()

    if args.command == "report":
        print_report(args.out)
        return 0

    pipeline = IntakePipeline(out_dir=args.out)
    if args.command == "once":
        results = process_folder(pipeline, args.inbox)
    else:
        results = watch(pipeline, args.inbox, interval=args.interval, max_cycles=args.max_cycles)

    for result in results:
        reason = "; ".join(result.reasons)
        print(f"{result.status:<10} {result.file:<28} {result.doc_type:<8} {result.duration_ms:>7.1f} ms  {reason}")
    print(f"\n{len(results)} documents handled")
    return 0


if __name__ == "__main__":
    sys.exit(main())
