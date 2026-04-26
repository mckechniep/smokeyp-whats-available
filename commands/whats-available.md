---
description: Find relevant local Codex skills, plugins, apps, agents, and MCP servers for a task.
argument-hint: "[task description]"
---

# What's Available

Invoke this command as `/smokeyp-whats-available:whats-available`.

Use `$whats-available` for this request.

If the user supplied a task after the command, use that as the task description. If they supplied no task, ask one concise question: "What task are you trying to do?"

Inventory the local Codex environment and report matching capabilities. Put capabilities that appear usable in the current session first, then capabilities that are installed on disk but inactive, disabled, or likely require enabling/restarting.

Prefer running `python3 scripts/whats_available.py report --task "<task>"` from this plugin root when filesystem access is available. If the script cannot run, perform the same checks manually from the command instructions in `$whats-available`.

Do not edit files, install dependencies, enable plugins, or change config from this command unless the user separately asks you to.
