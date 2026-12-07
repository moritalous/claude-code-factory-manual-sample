"""Tests for factory/tools/guard.py, against a throwaway git repository."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GUARD = Path(__file__).resolve().parents[1] / "tools" / "guard.py"
BOT = "factory-app[bot]"
CONFIG = {
    "integrations": {
        "board": {"botLogins": [BOT], "teamLogins": ["owner"]},
        "codehost": {"botLogins": [BOT], "teamLogins": ["owner"]},
        "harness": {"use": "claude-code"},
    },
    "workers": {"learn": {"timeoutSecs": 3000}},
}


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.git("init", "-q", "-b", "main")
        self.write("factory/instance/factory-config.json", json.dumps(CONFIG, indent=2))
        self.write("factory/instance/rules.md", "rules\n")
        self.write(".github/workflows/x.yml", "on: push\n")
        self.write("app/page.tsx", "page\n")
        self.base = self.commit("base", "owner")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args, name="owner"):
        env = dict(os.environ, GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL="a@example.com",
                   GIT_COMMITTER_NAME=name, GIT_COMMITTER_EMAIL="a@example.com")
        return subprocess.run(["git", *args], cwd=self.repo, env=env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def write(self, path, text):
        p = self.repo / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def commit(self, message, name):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message, name=name)
        return self.git("rev-parse", "HEAD")

    def guard(self, head, author):
        return subprocess.run([sys.executable, str(GUARD), "--base", self.base, "--head", head, "--author", author],
                              cwd=self.repo, capture_output=True, text=True)

    def config_with(self, edit):
        cfg = json.loads(json.dumps(CONFIG))
        edit(cfg)
        self.write("factory/instance/factory-config.json", json.dumps(cfg, indent=2))

    def test_bot_may_change_the_app(self):
        self.write("app/page.tsx", "new page\n")
        self.assertEqual(self.guard(self.commit("app", BOT), BOT).returncode, 0)

    def test_bot_may_change_the_model(self):
        self.config_with(lambda c: c["integrations"]["harness"].update(model="some-model"))
        r = self.guard(self.commit("model", BOT), BOT)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_bot_may_not_change_other_config(self):
        for edit in (lambda c: c["integrations"]["board"]["teamLogins"].append("someone"),
                     lambda c: c["integrations"]["codehost"].update(botLogins=[]),
                     lambda c: c["workers"]["learn"].update(timeoutSecs=9999),
                     lambda c: c["integrations"]["harness"].update(extraArgs=["--x"])):
            self.config_with(edit)
            head = self.commit("config", BOT)
            self.assertEqual(self.guard(head, BOT).returncode, 1)
            self.git("reset", "-q", "--hard", self.base)

    def test_bot_may_not_change_the_factory_or_workflows(self):
        for path in ("factory/instance/rules.md", ".github/workflows/x.yml", ".gitmodules", "factory/tools/new.py"):
            self.write(path, "changed\n")
            head = self.commit(path, BOT)
            self.assertEqual(self.guard(head, BOT).returncode, 1, path)
            self.git("reset", "-q", "--hard", self.base)
            self.git("clean", "-qfd")

    def test_a_bot_commit_in_a_persons_pull_request_is_checked(self):
        self.write("factory/instance/rules.md", "looser rules\n")
        self.assertEqual(self.guard(self.commit("rules", BOT), "owner").returncode, 1)

    def test_a_person_may_change_anything(self):
        self.write("factory/instance/rules.md", "new rules\n")
        self.config_with(lambda c: c["integrations"]["board"]["teamLogins"].append("someone"))
        self.assertEqual(self.guard(self.commit("person", "owner"), "owner").returncode, 0)


if __name__ == "__main__":
    unittest.main()
