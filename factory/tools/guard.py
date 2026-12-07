#!/usr/bin/env python3
"""Fail a pull request in which the factory changes the factory.

    guard.py --base <sha> --head <sha> --author <login>

A pull request is the factory's when its author, or the author of any of its commits, is one of the
bot logins in factory/instance/factory-config.json as it stands at <base> (so a change cannot let
itself through by editing that list). In such a pull request:

- nothing under .github/ or .gitmodules may change;
- nothing under factory/ may change except factory/instance/factory-config.json;
- in that file, only the keys in EDITABLE may change.

A person's own pull request is not checked. Runs in the factory-guard workflow; make that check a
required status on main so the rule holds whatever the agent was told. Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys

CONFIG = "factory/instance/factory-config.json"
# The config keys the factory may change itself, as paths into the JSON.
EDITABLE = [("integrations", "harness", "model")]
FROZEN_PREFIXES = ("factory/", ".github/")
FROZEN_FILES = (".gitmodules",)


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def bot_logins(config: dict) -> set[str]:
    integ = config.get("integrations", {})
    return {login for kind in ("board", "codehost") for login in integ.get(kind, {}).get("botLogins", [])}


def strip_editable(config: dict) -> dict:
    config = json.loads(json.dumps(config))
    for path in EDITABLE:
        node = config
        for key in path[:-1]:
            node = node.get(key) if isinstance(node, dict) else None
            if node is None:
                break
        if isinstance(node, dict):
            node.pop(path[-1], None)
    return config


def violations(changed: list[str], base_config: dict, head_config: dict | None) -> list[str]:
    found = []
    for path in changed:
        if path == CONFIG:
            continue
        if path in FROZEN_FILES or path.startswith(FROZEN_PREFIXES):
            found.append(f"{path}: the factory may not change this file")
    if CONFIG in changed:
        if head_config is None:
            found.append(f"{CONFIG}: the factory may not delete this file")
        elif strip_editable(base_config) != strip_editable(head_config):
            allowed = ", ".join(".".join(p) for p in EDITABLE)
            found.append(f"{CONFIG}: the factory may change only {allowed}")
    return found


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base", required=True)
    ap.add_argument("--head", required=True)
    ap.add_argument("--author", required=True)
    args = ap.parse_args(argv)

    base_config = json.loads(git("show", f"{args.base}:{CONFIG}"))
    bots = bot_logins(base_config)
    committers = set(git("log", "--format=%an", f"{args.base}..{args.head}").split())
    by_factory = args.author in bots or bool(committers & bots)
    if not by_factory:
        print(f"not the factory's pull request (author {args.author}); nothing to check")
        return 0

    changed = git("diff", "--name-only", f"{args.base}...{args.head}").split()
    try:
        head_config = json.loads(git("show", f"{args.head}:{CONFIG}"))
    except subprocess.CalledProcessError:
        head_config = None
    found = violations(changed, base_config, head_config)
    for line in found:
        print(f"::error::{line}")
    if found:
        return 1
    print(f"the factory's pull request changes only what it may ({len(changed)} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
