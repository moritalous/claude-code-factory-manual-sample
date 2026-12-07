#!/usr/bin/env python3
"""Plan factory runs on GitHub Actions from a rendered bundle.

    plan.py schedule --bundle <dir> --workflow <file> [--check]
        Write one `cron:` line per distinct worker schedule between the workflow's BEGIN/END
        markers (or, with --check, fail when they are out of date).

    plan.py matrix --bundle <dir> (--cron "<expr>" | --worker <name> [--item <id>])
        Print the job matrix for a scheduled event (every enabled worker on that cron) or a manual
        dispatch (one worker, or `smoke`), as {"include": [...]}: worker, item, timeout-minutes and
        the worker's GitHub App permissions.

Schedules are read as UTC: GitHub Actions has no other zone, so a worker whose timezone is not UTC
is refused rather than run at the wrong hour. Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PERMISSIONS = HERE.parent / "github-permissions.json"
BEGIN, END = "# BEGIN factory schedules", "# END factory schedules"
ITEM_RE = re.compile(r"[0-9]{1,10}")
SMOKE = "smoke"
SMOKE_MINUTES = 15
# The runner's own budget past the worker's timeout: setup, render, clone, and the run's teardown.
JOB_MARGIN_MINUTES = 15


def _workers(bundle: Path) -> dict:
    workers = json.loads((bundle / "workers.json").read_text())
    for name, w in workers.items():
        tz = w.get("timezone") or "UTC"
        if tz not in ("UTC", "Etc/UTC"):
            raise SystemExit(f"worker {name}: timezone {tz}; GitHub Actions schedules run in UTC, so set "
                             "instance.timezone (or the worker's) to UTC and write its schedule in UTC")
    return workers


def _permissions(worker: str) -> dict:
    table = json.loads(PERMISSIONS.read_text())
    return table.get(worker) or table["default"]


def _entry(worker: str, timeout_secs: int, item: str = "") -> dict:
    return {"worker": worker, "item": item, "timeout": -(-timeout_secs // 60) + JOB_MARGIN_MINUTES,
            "permissions": _permissions(worker)}


def schedule_lines(workers: dict) -> list[str]:
    by_cron: dict[str, list[str]] = {}
    for name, w in sorted(workers.items()):
        if w.get("schedule"):
            by_cron.setdefault(w["schedule"], []).append(name)
    return [f'    - cron: "{cron}"  # {", ".join(names)}' for cron, names in sorted(by_cron.items())]


def cmd_schedule(args) -> int:
    path = Path(args.workflow)
    text = path.read_text()
    head, sep, rest = text.partition(BEGIN)
    old, sep2, tail = rest.partition(END)
    if not sep or not sep2:
        raise SystemExit(f"{path}: no '{BEGIN}' ... '{END}' block")
    indent = head.rsplit("\n", 1)[-1]
    lines = schedule_lines(_workers(Path(args.bundle)))
    new = head + BEGIN + " (factory/tools/plan.py schedule; do not edit)\n" + "\n".join(lines) + "\n" + indent + END + tail
    if args.check:
        if new != text:
            print(f"{path}: schedules are out of date; run factory/tools/plan.py schedule", file=sys.stderr)
            return 1
        return 0
    path.write_text(new)
    return 0


def cmd_matrix(args) -> int:
    workers = _workers(Path(args.bundle))
    item = args.item or ""
    if item and not ITEM_RE.fullmatch(item):
        raise SystemExit(f"--item {item!r}: an issue number only")
    if args.worker:
        if args.worker == SMOKE:
            include = [dict(_entry(SMOKE, 0), timeout=SMOKE_MINUTES)]
        elif args.worker in workers:
            include = [_entry(args.worker, int(workers[args.worker]["runTimeoutSecs"]), item)]
        else:
            raise SystemExit(f"no worker {args.worker!r}; have {sorted(workers)} and {SMOKE}")
    else:
        include = [_entry(name, int(w["runTimeoutSecs"])) for name, w in sorted(workers.items())
                   if w.get("schedule") == args.cron]
    print(json.dumps({"include": include}, separators=(",", ":")))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("schedule")
    s.add_argument("--bundle", required=True)
    s.add_argument("--workflow", required=True)
    s.add_argument("--check", action="store_true")
    m = sub.add_parser("matrix")
    m.add_argument("--bundle", required=True)
    g = m.add_mutually_exclusive_group(required=True)
    g.add_argument("--cron")
    g.add_argument("--worker")
    m.add_argument("--item")
    args = ap.parse_args(argv)
    return cmd_schedule(args) if args.cmd == "schedule" else cmd_matrix(args)


if __name__ == "__main__":
    sys.exit(main())
