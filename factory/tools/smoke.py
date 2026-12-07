#!/usr/bin/env python3
"""Check a runner is set up for the factory, running no worker: the GitHub App token reads the repo,
and Claude Code answers through Workload Identity Federation (one short model call).

Run by the factory workflow for the `smoke` worker, with the run step's environment. Exits non-zero
on the first check that fails. Stdlib only."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[1] / "instance" / "factory-config.json"


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'} {name}{': ' + detail if detail else ''}")
    if not ok:
        sys.exit(1)


def main() -> int:
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    gh = subprocess.run(["gh", "api", f"repos/{repo}", "--jq", ".full_name"], capture_output=True, text=True)
    check("gh reads the repo with the App token", gh.returncode == 0 and gh.stdout.strip() == repo,
          gh.stdout.strip() or gh.stderr.strip()[-300:])
    check("ANTHROPIC_API_KEY is unset (it would override federation)", not os.environ.get("ANTHROPIC_API_KEY"))
    missing = [v for v in ("ANTHROPIC_IDENTITY_TOKEN_FILE", "ANTHROPIC_FEDERATION_RULE_ID", "ANTHROPIC_ORGANIZATION_ID")
               if not os.environ.get(v)]
    check("federation variables are set", not missing, ", ".join(missing))
    # Ask the model the workers use (integrations.harness.model), so the smoke run proves that one is reachable.
    model = json.loads(CONFIG.read_text())["integrations"]["harness"].get("model")
    argv = ["claude", "-p", "--output-format", "json", "--no-session-persistence",
            "--strict-mcp-config", "--permission-mode", "dontAsk", "--max-turns", "1"]
    if model:
        argv += ["--model", model]
    with tempfile.TemporaryDirectory() as config:
        env = dict(os.environ, CLAUDE_CONFIG_DIR=config)
        run = subprocess.run(argv + ["--", "Reply with the single word ok."],
                             capture_output=True, text=True, env=env, timeout=300)
    try:
        out = json.loads(run.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        out = {}
    answer = str(out.get("result") or "").strip().lower()
    check("Claude Code answers", run.returncode == 0 and not out.get("is_error") and "ok" in answer,
          answer[:200] or run.stderr.strip()[-300:])
    print(f"model: {model or '(Claude Code default)'}; used: {', '.join(sorted(out.get('modelUsage') or {})) or '?'}")
    print(f"cost: {out.get('total_cost_usd')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
