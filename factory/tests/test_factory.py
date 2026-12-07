"""Tests for the Claude Code harness and the GitHub Actions planning tool.

    python3 -m unittest discover -s factory/tests
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

FACTORY = Path(__file__).resolve().parents[1]
MANUAL = FACTORY / "manual"
INSTANCE = FACTORY / "instance"
HOST = INSTANCE / "hosts" / "github-actions.json"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


harness = _load("claude_code", INSTANCE / "integrations" / "harness" / "claude-code" / "client.py")
plan = _load("plan", FACTORY / "tools" / "plan.py")


def render(out: Path) -> None:
    subprocess.run([sys.executable, str(MANUAL / "runtime" / "render" / "render.py"), "--instance", str(INSTANCE),
                    "--host", str(HOST), "--out", str(out)], check=True, capture_output=True)


class HarnessTest(unittest.TestCase):
    def test_contract(self):
        for fn in ("render", "install", "command", "result"):
            self.assertTrue(callable(getattr(harness, fn)))
        readme = (INSTANCE / "integrations" / "harness" / "claude-code" / "README.md").read_text()
        for cap in ("render", "install", "command", "result"):
            self.assertIn(f"`{cap}`", readme)

    def test_render_refuses_oversized_context(self):
        with self.assertRaises(ValueError):
            harness.render({}, bundle="/b", workers={"w": {"context": [{"path": "/b/x", "chars": 60_000}]}},
                           mcp_servers={})

    def test_install_and_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle, home = Path(tmp, "bundle"), Path(tmp, "home")
            skill = bundle / "skills" / "board-github"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("---\nname: board-github\ndescription: d\n---\n")
            ctx = bundle / "modules" / "m" / "ctx.md"
            ctx.parent.mkdir(parents=True)
            ctx.write_text("context line")
            files = harness.render({}, bundle=str(bundle), workers={"triage": {
                "context": [{"path": str(ctx), "chars": 12}], "skills": [str(skill / "SKILL.md")]}},
                mcp_servers={"board": {"command": "python3", "args": [], "env": {}}})
            for rel, text in files.items():
                (bundle / rel).parent.mkdir(parents=True, exist_ok=True)
                (bundle / rel).write_text(text)
            self.assertEqual(json.loads(files["claude/triage/mcp.json"])["mcpServers"]["board"]["command"], "python3")
            cfg = {"use": "claude-code", "home": str(home)}
            harness.install(cfg, bundle, "triage")
            wdir = home / "workers" / "triage"
            self.assertEqual(os.readlink(wdir / ".claude" / "skills" / "board-github"), str(skill))
            self.assertEqual((wdir / "context.md").read_text(), "context line")
            argv = harness.command(cfg, bundle=bundle, worker="triage", instruction="Read it.", model="m1")
            self.assertEqual(argv[:3], ["env", f"CLAUDE_CONFIG_DIR={wdir / 'config'}", "claude"])
            self.assertEqual(argv[-2:], ["--", "Read it."])
            for flag in ("-p", "--verbose", "--strict-mcp-config", "--no-session-persistence"):
                self.assertIn(flag, argv)
            self.assertEqual(argv[argv.index("--output-format") + 1], "stream-json")
            self.assertEqual(argv[argv.index("--permission-mode") + 1], "bypassPermissions")
            self.assertEqual(argv[argv.index("--setting-sources") + 1], "project,local")
            self.assertEqual(argv[argv.index("--add-dir") + 1], str(wdir))
            self.assertEqual(argv[argv.index("--append-system-prompt-file") + 1], str(wdir / "context.md"))
            self.assertEqual(argv[argv.index("--model") + 1], "m1")

    def test_result(self):
        events = [{"type": "system", "subtype": "init"},
                  {"type": "assistant", "message": {"content": [{"type": "text", "text": "Picked #3."},
                                                                {"type": "tool_use", "name": "Bash", "input": {}}]}},
                  {"type": "result", "subtype": "success", "result": "Done.", "total_cost_usd": 0.123456}]
        stream = "\n".join(json.dumps(e) for e in events) + "\nnot json\n"
        self.assertEqual(harness.result({}, stream), {"text": "Picked #3.\n[tool] Bash", "credits": 0.1235})
        self.assertEqual(harness.result({}, "\n".join(stream.splitlines()[:2]))["credits"], None)
        self.assertEqual(harness.result({}, ""), {"text": "", "credits": None})


class PlanTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.bundle = Path(cls.tmp.name, "bundle")
        render(cls.bundle)
        cls.workers = json.loads((cls.bundle / "workers.json").read_text())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def matrix(self, *args) -> list[dict]:
        from contextlib import redirect_stdout
        from io import StringIO
        buf = StringIO()
        with redirect_stdout(buf):
            plan.main(["matrix", "--bundle", str(self.bundle), *args])
        return json.loads(buf.getvalue())["include"]

    def test_scheduled_cron_selects_its_workers(self):
        cron = self.workers["triage"]["schedule"]
        names = [e["worker"] for e in self.matrix("--cron", cron)]
        self.assertIn("triage", names)
        self.assertEqual(self.matrix("--cron", "1 2 3 4 5"), [])

    def test_dispatch(self):
        [entry] = self.matrix("--worker", "implement", "--item", "12")
        self.assertEqual(entry["item"], "12")
        self.assertEqual(entry["permissions"]["actions"], "write")
        self.assertEqual(entry["timeout"], -(-self.workers["implement"]["runTimeoutSecs"] // 60) + plan.JOB_MARGIN_MINUTES)
        [triage] = self.matrix("--worker", "triage")
        self.assertEqual(triage["permissions"], {"contents": "read", "issues": "write", "pull-requests": "read"})
        [smoke] = self.matrix("--worker", "smoke")
        self.assertEqual(smoke["timeout"], plan.SMOKE_MINUTES)

    def test_dispatch_refuses_bad_input(self):
        with self.assertRaises(SystemExit):
            self.matrix("--worker", "nope")
        with self.assertRaises(SystemExit):
            self.matrix("--worker", "triage", "--item", "1; rm -rf /")

    def test_jobs_fit_the_token_hour(self):
        for name, w in self.workers.items():
            self.assertLess(w["runTimeoutSecs"], 3600, f"{name} outlives its one-hour tokens")

    def test_workflow_schedules_are_current(self):
        self.assertEqual(plan.main(["schedule", "--bundle", str(self.bundle), "--workflow",
                                    str(FACTORY.parent / ".github" / "workflows" / "factory.yml"), "--check"]), 0)


if __name__ == "__main__":
    unittest.main()
