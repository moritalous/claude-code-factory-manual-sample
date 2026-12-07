#!/usr/bin/env python3
"""Print the newest run record in a worker's record directory as a Markdown job summary.

    summary.py <stateDir>/runs/<worker>

Only the status, timing, cost and one-line summary: never the trace or the error, because the job
summary of a public repository is public. The summary is masked once more for token shapes the
runner does not know (Anthropic tokens and JWTs)."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

EXTRA_TOKENS = re.compile(r"sk-ant-[A-Za-z0-9_-]{8,}|eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")


def main() -> int:
    records = sorted(Path(sys.argv[1]).glob("*.json"))
    if not records:
        print("No run record was written.")
        return 0
    rec = json.loads(records[-1].read_text())
    summary = EXTRA_TOKENS.sub("***", rec.get("summary") or "").replace("|", "\\|")
    print(f"### {rec.get('worker')}: {rec.get('status')}\n")
    print("| run | item | duration | cost (USD, estimate) |\n|---|---|---|---|")
    print(f"| `{rec.get('runId')}` | {rec.get('item') or '-'} | {int(rec.get('duration_ms') or 0) // 1000}s "
          f"| {rec.get('credits', '-')} |\n")
    print(f"> {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
