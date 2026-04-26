---
name: whats-available
description: Explicit-only capability router for `/whats-available` style requests. Use only when the user explicitly invokes the command or asks to use this skill/plugin to find relevant installed Codex skills, plugins, apps, agents, or MCP servers for a task.
---

# What's Available

Use this skill only for explicit command-style routing requests, especially `/whats-available` or `/smokeyp-whats-available:whats-available`.

Your job is to inspect what is locally available for the user's desired task and recommend a workflow. This is not a generic search task and it should not browse the internet.

## Intake

- If the user included a task description after the command, use it directly.
- If the user only invoked the command, ask: "What task are you trying to do?"
- Keep the command read-only unless the user separately asks to enable, install, or modify something.

## Inventory Rules

Prefer running the plugin helper:

```bash
python3 scripts/whats_available.py report --task "<task description>"
```

Run it from the plugin root. If that is not possible, manually inspect:

- `~/.codex/skills`
- `~/.agents/skills`
- `~/.codex/plugins`
- `~/.agents/plugins`
- `~/.codex/plugins/cache`
- `~/.agents/plugins/marketplace.json`
- `~/.codex/config.toml`
- `.codex-plugin/plugin.json`, `.app.json`, `.mcp.json`, `agents/openai.yaml`, and `SKILL.md` files under discovered capability roots

For each candidate, record both the Codex-facing path and the resolved real path. Treat symlinks as first-class:

- Use the Codex-facing path to determine what Codex can see.
- Use the resolved real path to classify metadata.
- Deduplicate by resolved real path plus declared capability id.
- Warn about broken symlinks, missing metadata at the target, and duplicate ids from different real paths.

## Classification

Group capabilities by type:

- `skill`
- `plugin`
- `command`
- `app`
- `mcp`
- `agent`
- `marketplace-entry`

Track status separately from relevance:

- `usable-now`: enabled or visible to the current session from the available context.
- `installed-active`: enabled in config or exposed by an enabled plugin, but current-session loading is inferred rather than guaranteed.
- `installed-inactive`: present on disk but disabled, from a disabled plugin, or only listed in marketplace.
- `explicit-only`: requires explicit invocation; do not treat this as bad.
- `implicit-capable`: may auto-activate from its metadata.
- `unknown`: metadata is missing or the host state cannot be inferred.

## Ranking

Rank candidates by:

1. Current-session usability.
2. Task relevance.
3. Specificity to the requested task.
4. Low setup friction.
5. Whether it composes cleanly with other matches.

Use a simple confidence label: `strong`, `possible`, or `weak`.

Relevance should be evidence-backed. Say which words, descriptions, tags, or metadata matched.

## Response Format

Return a concise report:

```text
Recommended Workflow
1. ...

Usable Now
- Name: ...
  Type: ...
  Status: ...
  Why it matches: ...
  Invoke/use: ...

Installed But Not Active
- Name: ...
  Type: ...
  Status: ...
  Why it might help: ...
  Activation note: ...

Not Recommended
- Name: ...
  Reason: ...

Notes
- Symlink or duplicate warnings, if any.
```

Do not dump every installed item unless the user asks for a full inventory. Focus on matches and near misses that affect the workflow choice.
