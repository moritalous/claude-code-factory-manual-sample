# Harness: claude-code

Runs each agent worker as one headless turn of [Claude Code](https://code.claude.com/docs/en/headless).
The instance selects it with `"integrations": {"harness": {"use": "claude-code"}}`; the Manual's
renderer finds it here before its own integrations, so the Manual itself is unchanged.

- `render` writes, per agent worker, `claude/<worker>/worker.json` (the bundle paths of its context
  files and its skills) and `claude/<worker>/mcp.json` (the renderer's MCP servers in the
  `--mcp-config` shape). The render fails when a worker's context passes 32 files, 100,000
  characters, or 50,000 from one file.
- `install` rebuilds `<home>/workers/<worker>/`: `.claude/skills/<name>` links to each of the worker's
  skills in the bundle, `context.md` joins its context files, and `config/` is an empty
  `CLAUDE_CONFIG_DIR`. `<home>` is `FACTORY_CLAUDE_HOME`, else `home`, else `~/.claude-factory`.
- `command` runs `claude -p --output-format stream-json --verbose --permission-mode bypassPermissions
  --setting-sources project,local --strict-mcp-config --mcp-config <mcp.json> --add-dir <worker dir>
  --no-session-persistence` (plus `--append-system-prompt-file <context.md>` when the worker has
  context, `--model`, `--max-turns`, `extraArgs`) under `env CLAUDE_CONFIG_DIR=<worker dir>/config`,
  with the instruction after `--`.
- `result` reads the stream: assistant text blocks and one `[tool] <name>` line per tool call become
  the text; the credits are the final `result` event's `total_cost_usd`, Claude Code's own estimate in
  USD (not Kiro credits). A run with no `result` event reports `None`.

## Keeping the user's setup out

Skills reach the agent through `--add-dir`, which loads `<dir>/.claude/skills/` and discloses each
skill progressively. `CLAUDE_CONFIG_DIR` points at a directory of the factory's own, and
`--setting-sources project,local` leaves out user settings, so the running user's `~/.claude`
(settings, skills, memory) is not loaded. The checkout's own `CLAUDE.md`, `.claude/` settings, hooks
and skills are loaded on purpose: the Manual has every run follow the repo's own agent files.
`--strict-mcp-config` keeps every MCP server but the renderer's out.

## Running headless

`bypassPermissions` is refused when Claude Code runs as root, so a host runs it as a normal user
(GitHub-hosted runners do). Authentication is not this harness's: the host sets Workload Identity
Federation (`ANTHROPIC_IDENTITY_TOKEN_FILE`, `ANTHROPIC_FEDERATION_RULE_ID`,
`ANTHROPIC_ORGANIZATION_ID`, and `ANTHROPIC_SERVICE_ACCOUNT_ID` / `ANTHROPIC_WORKSPACE_ID` as the rule
needs), which `ENV` keeps in every run. Do not also set `ANTHROPIC_API_KEY`: it takes precedence over
federation.

```json
"integrations": { "harness": { "use": "claude-code", "model": "claude-sonnet-5-5" } }
```
