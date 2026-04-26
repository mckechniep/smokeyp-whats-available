# SmokeyP What's Available

Explicit local Codex capability router for `/smokeyp-whats-available:whats-available`.

The command asks for, or accepts inline, a task description. It then inventories locally visible Codex capabilities, including symlinked skills and plugins, and recommends a workflow with usable-now matches above installed but inactive options.

## Command

```text
/smokeyp-whats-available:whats-available <task description>
```

The short conceptual name is `/whats-available`, but this local plugin follows the existing namespaced command convention used by Codex plugins.

## What It Checks

- `~/.codex/skills`
- `~/.agents/skills`
- `~/.codex/plugins`
- `~/.agents/plugins`
- `~/.codex/plugins/cache`
- `~/.agents/plugins/marketplace.json`
- `~/.codex/config.toml`
- symlink targets for every discovered capability path

## Local Helper

Run from the plugin root:

```bash
python3 scripts/whats_available.py report --task "build a React app with Supabase auth"
```

The helper is read-only and uses only Python standard library modules.
