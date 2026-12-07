"""Claude Code as the factory's agent harness. See the Manual's integrations/harness/KIND.md and README.md here.

The renderer imports this file from the instance (instance/integrations/harness/claude-code/client.py)
and copies it into the bundle as scripts/integrations/harness/claude_code.py, where the runner uses it.
Stdlib only.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

DEFAULT_BINARY = "claude"
DEFAULT_HOME = "~/.claude-factory"
# The run keeps these even when the host profile's `env` allowlist omits them: where install puts the
# worker's files, and how Claude Code authenticates (Workload Identity Federation) and behaves in CI.
ENV = (
    "FACTORY_CLAUDE_HOME",
    "ANTHROPIC_IDENTITY_TOKEN_FILE",
    "ANTHROPIC_FEDERATION_RULE_ID",
    "ANTHROPIC_ORGANIZATION_ID",
    "ANTHROPIC_SERVICE_ACCOUNT_ID",
    "ANTHROPIC_WORKSPACE_ID",
    "DISABLE_AUTOUPDATER",
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC",
)
# A bound of our own on what a worker's context may add to the system prompt, so a module cannot
# silently crowd out the prompt the run is about.
MAX_CONTEXT_FILES, MAX_CONTEXT_CHARS, MAX_FILE_CHARS = 32, 100_000, 50_000


def _home(cfg: dict) -> Path:
    """The factory's own directory for Claude Code, never the user's ~/.claude."""
    return Path(os.path.expanduser(os.environ.get("FACTORY_CLAUDE_HOME") or cfg.get("home") or DEFAULT_HOME))


def _spec_file(worker: str) -> str:
    return f"claude/{worker}/worker.json"


def _mcp_file(worker: str) -> str:
    return f"claude/{worker}/mcp.json"


def _worker_dir(cfg: dict, worker: str) -> Path:
    return _home(cfg) / "workers" / worker


def render(cfg: dict, *, bundle: str, workers: dict[str, dict], mcp_servers: dict[str, dict]) -> dict[str, str]:
    """Per agent worker: worker.json (its context files and skills, as bundle paths) and mcp.json (the
    renderer's MCP servers, in Claude Code's --mcp-config shape)."""
    files = {}
    for worker, load in sorted(workers.items()):
        context = load.get("context", [])
        total = sum(c["chars"] for c in context)
        big = [c["path"] for c in context if c["chars"] > MAX_FILE_CHARS]
        if len(context) > MAX_CONTEXT_FILES or total > MAX_CONTEXT_CHARS or big:
            raise ValueError(f"worker {worker}: {len(context)} context files, {total} characters"
                             f"{', too long: ' + ', '.join(big) if big else ''}; this harness loads at most "
                             f"{MAX_CONTEXT_FILES} files, {MAX_CONTEXT_CHARS} characters, {MAX_FILE_CHARS} per file")
        spec = {"context": [c["path"] for c in context], "skills": list(load.get("skills", []))}
        files[_spec_file(worker)] = json.dumps(spec, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        files[_mcp_file(worker)] = json.dumps({"mcpServers": mcp_servers}, indent=2, sort_keys=True,
                                              ensure_ascii=False) + "\n"
    return files


def install(cfg: dict, bundle: Path, worker: str) -> None:
    """Lay out the worker's directory under the factory's Claude home, rebuilt on every run:

        <home>/workers/<worker>/.claude/skills/<name> -> <bundle>/skills/<name>   (passed with --add-dir)
        <home>/workers/<worker>/context.md                                        (--append-system-prompt-file)
        <home>/workers/<worker>/config/                                           (CLAUDE_CONFIG_DIR)

    Every name is the factory's own, so this never touches the user's ~/.claude."""
    spec = json.loads((bundle / _spec_file(worker)).read_text())
    wdir = _worker_dir(cfg, worker)
    skills = wdir / ".claude" / "skills"
    if skills.exists():
        shutil.rmtree(skills)
    skills.mkdir(parents=True)
    for skill_md in spec["skills"]:
        src = Path(skill_md).parent
        (skills / src.name).symlink_to(src, target_is_directory=True)
    parts = [Path(p).read_text() for p in spec["context"]]
    (wdir / "context.md").write_text("\n\n".join(parts))
    (wdir / "config").mkdir(parents=True, exist_ok=True)


def command(cfg: dict, *, bundle: Path, worker: str, instruction: str, model: str | None) -> list[str]:
    """One headless turn: print mode, stream-json, every tool allowed, user-level settings kept out."""
    wdir = _worker_dir(cfg, worker)
    spec_path = bundle / _spec_file(worker)
    has_context = spec_path.exists() and bool(json.loads(spec_path.read_text()).get("context"))
    argv = ["env", f"CLAUDE_CONFIG_DIR={wdir / 'config'}",
            cfg.get("binary") or DEFAULT_BINARY, "-p",
            "--output-format", "stream-json", "--verbose",
            "--permission-mode", "bypassPermissions",
            "--setting-sources", cfg.get("settingSources") or "project,local",
            "--strict-mcp-config", "--mcp-config", str(bundle / _mcp_file(worker)),
            "--add-dir", str(wdir),
            "--no-session-persistence"]
    if has_context:
        argv += ["--append-system-prompt-file", str(wdir / "context.md")]
    model = model or cfg.get("model")
    if model:
        argv += ["--model", model]
    if cfg.get("maxTurns"):
        argv += ["--max-turns", str(cfg["maxTurns"])]
    return argv + list(cfg.get("extraArgs", [])) + ["--", instruction]


def result(cfg: dict, stdout: str) -> dict:
    """Read stream-json: the assistant's text, a `[tool] <name>` line per tool call, and the cost the
    final `result` event reports (total_cost_usd, Claude Code's own client-side estimate in USD). A run
    cut off before its result event reports no cost: None, never a guess."""
    lines: list[str] = []
    final, cost = "", None
    for raw in (stdout or "").splitlines():
        try:
            event = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "assistant":
            for block in (event.get("message") or {}).get("content") or []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "text" and (block.get("text") or "").strip():
                    lines.append(block["text"].strip())
                elif block.get("type") == "tool_use" and block.get("name"):
                    lines.append(f"[tool] {block['name']}")
        elif event.get("type") == "result":
            final = event.get("result") or "; ".join(event.get("errors") or []) or ""
            if isinstance(event.get("total_cost_usd"), (int, float)):
                cost = round(float(event["total_cost_usd"]), 4)
    text = "\n".join(lines).strip() or final
    return {"text": text, "credits": cost}
