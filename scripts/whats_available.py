#!/usr/bin/env python3
"""Inventory local Codex capabilities and rank them for a task."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python < 3.11 fallback is not expected here.
    tomllib = None  # type: ignore[assignment]


HOME = Path.home()
CODEX_CONFIG = HOME / ".codex" / "config.toml"
PLUGIN_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Capability:
    id: str
    name: str
    type: str
    display_path: str
    real_path: str
    description: str = ""
    status: str = "unknown"
    invocation: str = ""
    explicitness: str = "unknown"
    source: str = ""
    keywords: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    score: int = 0
    confidence: str = "weak"
    evidence: list[str] = field(default_factory=list)

    def searchable_text(self) -> str:
        return " ".join(
            [
                self.id,
                self.name,
                self.type,
                self.description,
                self.source,
                " ".join(self.keywords),
            ]
        ).lower()


def read_text(path: Path, limit: int = 160_000) -> str:
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            return handle.read(limit)
    except OSError:
        return ""


def load_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(read_text(path))
    except json.JSONDecodeError:
        return {}


def load_toml(path: Path) -> dict[str, Any]:
    if tomllib is None:
        return {}
    try:
        return tomllib.loads(read_text(path))
    except Exception:
        return {}


def path_label(path: Path) -> str:
    try:
        return "~/" + str(path.relative_to(HOME))
    except ValueError:
        return str(path)


def real_label(path: Path) -> str:
    try:
        return str(path.resolve(strict=True))
    except OSError:
        return str(path)


def iter_children(root: Path) -> Iterable[Path]:
    try:
        yield from sorted(root.iterdir(), key=lambda item: item.name.lower())
    except OSError:
        return


def iter_files(root: Path, name: str, max_depth: int = 5) -> Iterable[Path]:
    if not root.exists():
        return
    root_depth = len(root.parts)
    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        if len(current.parts) - root_depth >= max_depth:
            dirnames[:] = []
        dirnames[:] = [
            dirname
            for dirname in dirnames
            if dirname not in {".git", "node_modules", "__pycache__", ".venv"}
        ]
        if name in filenames:
            yield current / name


def parse_skill_frontmatter(path: Path) -> dict[str, str]:
    text = read_text(path, 24_000)
    meta: dict[str, str] = {}
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            for line in parts[1].splitlines():
                match = re.match(r"^\s*([A-Za-z0-9_-]+)\s*:\s*(.*)\s*$", line)
                if match:
                    meta[match.group(1)] = match.group(2).strip().strip('"')
    if "description" not in meta:
        match = re.search(r"^description:\s*(.+)$", text, re.MULTILINE)
        if match:
            meta["description"] = match.group(1).strip().strip('"')
    return meta


def parse_openai_yaml(path: Path) -> dict[str, str]:
    text = read_text(path, 16_000)
    values: dict[str, str] = {}
    for key in (
        "display_name",
        "short_description",
        "default_prompt",
        "brand_color",
        "allow_implicit_invocation",
    ):
        match = re.search(rf"^\s*{re.escape(key)}\s*:\s*(.+?)\s*$", text, re.MULTILINE)
        if match:
            values[key] = match.group(1).strip().strip('"').strip("'")
    return values


def config_state() -> tuple[dict[str, bool], dict[str, bool], dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    config = load_toml(CODEX_CONFIG)

    plugin_states: dict[str, bool] = {}
    for plugin_id, data in config.get("plugins", {}).items():
        if isinstance(data, dict) and "enabled" in data:
            plugin_states[str(plugin_id)] = bool(data["enabled"])

    skill_states: dict[str, bool] = {}
    for item in config.get("skills", {}).get("config", []) if isinstance(config.get("skills"), dict) else []:
        if isinstance(item, dict) and "path" in item:
            skill_states[str(Path(str(item["path"])).expanduser().resolve())] = bool(item.get("enabled", True))

    mcp_servers = {
        str(name): value
        for name, value in config.get("mcp_servers", {}).items()
        if isinstance(value, dict)
    }
    apps = {
        str(name): value
        for name, value in config.get("apps", {}).items()
        if isinstance(value, dict)
    }
    return plugin_states, skill_states, mcp_servers, apps


def plugin_status(plugin_id: str, plugin_states: dict[str, bool]) -> str:
    if plugin_id in plugin_states:
        return "usable-now" if plugin_states[plugin_id] else "installed-inactive"
    matching = [enabled for key, enabled in plugin_states.items() if key.split("@", 1)[0] == plugin_id]
    if matching:
        return "usable-now" if any(matching) else "installed-inactive"
    return "installed-active"


def skill_status(skill_path: Path, skill_states: dict[str, bool], source_plugin_status: str = "") -> str:
    resolved = str(skill_path.resolve()) if skill_path.exists() else str(skill_path)
    if resolved in skill_states:
        return "usable-now" if skill_states[resolved] else "installed-inactive"
    if source_plugin_status == "installed-inactive":
        return "installed-inactive"
    if source_plugin_status:
        return source_plugin_status
    return "usable-now"


def capability_from_skill(skill_file: Path, display_root: Path, skill_states: dict[str, bool], source: str = "", source_status: str = "") -> Capability:
    meta = parse_skill_frontmatter(skill_file)
    skill_dir = skill_file.parent
    yaml_meta = parse_openai_yaml(skill_dir / "agents" / "openai.yaml")
    declared = meta.get("name") or skill_dir.name
    display_name = yaml_meta.get("display_name") or declared
    description = yaml_meta.get("short_description") or meta.get("description", "")
    allow_implicit = yaml_meta.get("allow_implicit_invocation", "").lower()
    explicitness = "explicit-only" if allow_implicit == "false" else "implicit-capable" if allow_implicit == "true" else "unknown"
    invocation = yaml_meta.get("default_prompt") or f"Use ${declared}"
    warnings: list[str] = []
    if skill_file.is_symlink() or skill_dir.is_symlink() or display_root.is_symlink():
        warnings.append("symlinked")
    return Capability(
        id=declared,
        name=display_name,
        type="skill",
        display_path=path_label(skill_file),
        real_path=real_label(skill_file),
        description=description,
        status=skill_status(skill_file, skill_states, source_status),
        invocation=invocation,
        explicitness=explicitness,
        source=source,
        warnings=warnings,
    )


def discover_skills(skill_states: dict[str, bool]) -> list[Capability]:
    roots = [HOME / ".codex" / "skills", HOME / ".agents" / "skills"]
    caps: list[Capability] = []
    for root in roots:
        for item in iter_children(root):
            if item.name.startswith(".") and item.name != ".system":
                continue
            if item.is_dir():
                skill_file = item / "SKILL.md"
                if skill_file.exists():
                    caps.append(capability_from_skill(skill_file, item, skill_states, source=path_label(root)))
                elif item.is_symlink():
                    caps.append(
                        Capability(
                            id=item.name,
                            name=item.name,
                            type="skill",
                            display_path=path_label(item),
                            real_path=real_label(item),
                            status="unknown",
                            source=path_label(root),
                            warnings=["broken symlink or missing SKILL.md"],
                        )
                    )
    return caps


def discover_plugins(plugin_states: dict[str, bool], skill_states: dict[str, bool]) -> list[Capability]:
    roots = [
        PLUGIN_ROOT,
        HOME / ".codex" / "plugins",
        HOME / ".agents" / "plugins",
        HOME / ".codex" / "plugins" / "cache",
    ]
    caps: list[Capability] = []
    seen_plugin_files: set[str] = set()
    for root in roots:
        for manifest in iter_files(root, "plugin.json", max_depth=5):
            if ".codex-plugin" not in manifest.parts:
                continue
            real_manifest = real_label(manifest)
            if real_manifest in seen_plugin_files:
                continue
            seen_plugin_files.add(real_manifest)
            data = load_json(manifest)
            plugin_id = str(data.get("name") or manifest.parent.parent.name)
            interface = data.get("interface", {}) if isinstance(data.get("interface"), dict) else {}
            description = str(data.get("description") or interface.get("shortDescription") or "")
            keywords = [str(item) for item in data.get("keywords", []) if isinstance(item, str)]
            status = plugin_status(plugin_id, plugin_states)
            caps.append(
                Capability(
                    id=plugin_id,
                    name=str(interface.get("displayName") or plugin_id),
                    type="plugin",
                    display_path=path_label(manifest),
                    real_path=real_manifest,
                    description=description,
                    status=status,
                    invocation=", ".join(data.get("interface", {}).get("defaultPrompt", [])[:1]) if isinstance(data.get("interface", {}).get("defaultPrompt"), list) else "",
                    source=path_label(root),
                    keywords=keywords,
                    warnings=["symlinked"] if manifest.is_symlink() or manifest.parent.parent.is_symlink() else [],
                )
            )
            skills_rel = data.get("skills")
            if isinstance(skills_rel, str):
                skills_root = (manifest.parent.parent / skills_rel).resolve()
                for skill_file in iter_files(skills_root, "SKILL.md", max_depth=3):
                    caps.append(
                        capability_from_skill(
                            skill_file,
                            skills_root,
                            skill_states,
                            source=f"plugin:{plugin_id}",
                            source_status=status,
                        )
                    )
    return caps


def owning_plugin(command_file: Path, plugin_states: dict[str, bool]) -> tuple[str, str]:
    for parent in command_file.parents:
        manifest = parent / ".codex-plugin" / "plugin.json"
        if manifest.exists():
            data = load_json(manifest)
            plugin_id = str(data.get("name") or parent.name)
            return plugin_id, plugin_status(plugin_id, plugin_states)
    return command_file.parent.parent.name, "unknown"


def discover_commands(plugin_states: dict[str, bool]) -> list[Capability]:
    caps: list[Capability] = []
    roots = [
        PLUGIN_ROOT,
        HOME / ".codex" / "plugins",
        HOME / ".agents" / "plugins",
        HOME / ".codex" / "plugins" / "cache",
    ]
    for root in roots:
        if not root.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            current = Path(dirpath)
            if len(current.parts) - len(root.parts) > 5:
                dirnames[:] = []
            if current.name != "commands":
                continue
            for filename in sorted(filenames):
                if filename.endswith(".md"):
                    path = current / filename
                    text = read_text(path, 16_000)
                    desc_match = re.search(r"^description:\s*(.+)$", text, re.MULTILINE)
                    cmd_name = filename[:-3]
                    plugin_name, status = owning_plugin(path, plugin_states)
                    caps.append(
                        Capability(
                            id=f"{plugin_name}:{cmd_name}",
                            name=f"/{plugin_name}:{cmd_name}",
                            type="command",
                            display_path=path_label(path),
                            real_path=real_label(path),
                            description=desc_match.group(1).strip() if desc_match else "",
                            status=status if status != "unknown" else "installed-active",
                            invocation=f"/{plugin_name}:{cmd_name}",
                            explicitness="explicit-only",
                            source=f"plugin:{plugin_name}",
                            warnings=["symlinked"] if path.is_symlink() or current.parent.is_symlink() else [],
                        )
                    )
    return caps


def discover_marketplace_entries(plugin_states: dict[str, bool]) -> list[Capability]:
    caps: list[Capability] = []
    for marketplace in [HOME / ".agents" / "plugins" / "marketplace.json", HOME / ".codex" / "plugins" / "marketplace.json"]:
        data = load_json(marketplace)
        market_name = str(data.get("name") or marketplace.parent.name)
        for item in data.get("plugins", []) if isinstance(data.get("plugins"), list) else []:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "")
            if not name:
                continue
            status = plugin_status(f"{name}@{market_name}", plugin_states)
            source = item.get("source", {}) if isinstance(item.get("source"), dict) else {}
            path = str(source.get("path") or "")
            caps.append(
                Capability(
                    id=f"{name}@{market_name}",
                    name=name,
                    type="marketplace-entry",
                    display_path=path_label(marketplace),
                    real_path=real_label(marketplace),
                    description=f"Marketplace entry in {market_name}",
                    status=status if status != "installed-active" else "installed-inactive",
                    invocation=f"Enable plugin {name}@{market_name}",
                    source=path,
                )
            )
    return caps


def discover_mcp_and_apps(mcp_servers: dict[str, dict[str, Any]], apps: dict[str, dict[str, Any]]) -> list[Capability]:
    caps: list[Capability] = []
    for name, data in sorted(mcp_servers.items()):
        url = data.get("url")
        command = data.get("command")
        description = f"MCP server configured via {'url' if url else 'command' if command else 'config'}"
        caps.append(
            Capability(
                id=name,
                name=name,
                type="mcp",
                display_path=path_label(CODEX_CONFIG),
                real_path=real_label(CODEX_CONFIG),
                description=description,
                status="installed-active",
                invocation=f"Use MCP server {name}",
                source=str(url or command or "config.toml"),
                keywords=[name, str(url or ""), str(command or "")],
            )
        )
    for name, data in sorted(apps.items()):
        caps.append(
            Capability(
                id=name,
                name=name,
                type="app",
                display_path=path_label(CODEX_CONFIG),
                real_path=real_label(CODEX_CONFIG),
                description="App configured in Codex config",
                status="installed-active",
                invocation=f"Use app {name}",
                source=json.dumps(data, sort_keys=True)[:240],
                keywords=[name],
            )
        )
    return caps


def discover_agents() -> list[Capability]:
    caps: list[Capability] = []
    for root in [HOME / ".agents", HOME / ".codex"]:
        for agent_file in iter_files(root, "openai.yaml", max_depth=5):
            if "skills" in agent_file.parts:
                continue
            meta = parse_openai_yaml(agent_file)
            name = meta.get("display_name") or agent_file.parent.name
            caps.append(
                Capability(
                    id=agent_file.parent.name,
                    name=name,
                    type="agent",
                    display_path=path_label(agent_file),
                    real_path=real_label(agent_file),
                    description=meta.get("short_description", "Agent metadata"),
                    status="installed-active",
                    invocation=meta.get("default_prompt", f"Use agent {name}"),
                    source=path_label(root),
                    warnings=["symlinked"] if agent_file.is_symlink() or agent_file.parent.is_symlink() else [],
                )
            )
    return caps


def dedupe(caps: list[Capability]) -> list[Capability]:
    by_key: dict[tuple[str, str, str], Capability] = {}
    for cap in caps:
        key = (cap.type, cap.id, cap.real_path)
        if key not in by_key:
            by_key[key] = cap
            continue
        existing = by_key[key]
        if cap.display_path != existing.display_path:
            existing.warnings.append(f"also visible at {cap.display_path}")
    return list(by_key.values())


def tokenize(task: str) -> set[str]:
    stop = {
        "a",
        "an",
        "and",
        "are",
        "build",
        "create",
        "do",
        "for",
        "get",
        "how",
        "i",
        "in",
        "it",
        "make",
        "me",
        "my",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "tell",
        "to",
        "trying",
        "use",
        "want",
        "what",
        "with",
    }
    return {word for word in re.findall(r"[a-z0-9][a-z0-9_-]{2,}", task.lower()) if word not in stop}


def score_caps(caps: list[Capability], task: str) -> list[Capability]:
    words = tokenize(task)
    for cap in caps:
        text = cap.searchable_text()
        matches = sorted(word for word in words if word in text)
        cap.evidence = [f"matched: {', '.join(matches[:8])}"] if matches else []
        cap.score = len(matches) * 10
        if cap.status == "usable-now":
            cap.score += 8
        elif cap.status == "installed-active":
            cap.score += 5
        elif cap.status == "installed-inactive":
            cap.score -= 4
        if cap.explicitness == "explicit-only":
            cap.score += 1
        if cap.type == "skill":
            cap.score += 2
        elif cap.type == "command":
            cap.score -= 2
        if len(matches) >= 3:
            cap.confidence = "strong"
        elif matches:
            cap.confidence = "possible"
        else:
            cap.confidence = "weak"
    return sorted(caps, key=lambda cap: (cap.score, cap.status == "usable-now", cap.name.lower()), reverse=True)


def discover_all() -> list[Capability]:
    plugin_states, skill_states, mcp_servers, apps = config_state()
    caps: list[Capability] = []
    caps.extend(discover_skills(skill_states))
    caps.extend(discover_plugins(plugin_states, skill_states))
    caps.extend(discover_commands(plugin_states))
    caps.extend(discover_marketplace_entries(plugin_states))
    caps.extend(discover_mcp_and_apps(mcp_servers, apps))
    caps.extend(discover_agents())
    return dedupe(caps)


def render_report(caps: list[Capability], task: str, limit: int) -> str:
    ranked = score_caps(caps, task)
    matches = [cap for cap in ranked if cap.confidence != "weak"]
    usable = [cap for cap in matches if cap.status in {"usable-now", "installed-active"}][:limit]
    inactive = [cap for cap in matches if cap.status == "installed-inactive"][:limit]
    warnings = [cap for cap in ranked if cap.warnings][:10]

    lines: list[str] = []
    lines.append("Recommended Workflow")
    if usable:
        for index, cap in enumerate(usable[:5], start=1):
            lines.append(f"{index}. Use {cap.name} ({cap.type}) - {cap.evidence[0] if cap.evidence else cap.description}")
    else:
        lines.append("1. No strong local match found. Use the closest general-purpose capability or ask to install/enable a relevant plugin.")

    def section(title: str, items: list[Capability]) -> None:
        lines.append("")
        lines.append(title)
        if not items:
            lines.append("- None found.")
            return
        for cap in items:
            lines.append(f"- {cap.name}")
            lines.append(f"  Type: {cap.type}")
            lines.append(f"  Status: {cap.status}; {cap.explicitness}")
            lines.append(f"  Why it matches: {cap.evidence[0] if cap.evidence else cap.description or 'metadata match'}")
            if cap.invocation:
                lines.append(f"  Invoke/use: {cap.invocation}")
            lines.append(f"  Path: {cap.display_path}")
            if cap.real_path != cap.display_path:
                lines.append(f"  Real path: {cap.real_path}")

    section("Usable Now", usable)
    section("Installed But Not Active", inactive)

    lines.append("")
    lines.append("Not Recommended")
    weak_named = [cap for cap in ranked if cap.confidence == "weak" and cap.evidence][:5]
    if weak_named:
        for cap in weak_named:
            lines.append(f"- {cap.name}: weak task match.")
    else:
        lines.append("- No near-miss capabilities worth calling out.")

    lines.append("")
    lines.append("Notes")
    lines.append(f"- Inventory scanned {len(caps)} capabilities.")
    if warnings:
        for cap in warnings:
            lines.append(f"- {cap.name}: {'; '.join(dict.fromkeys(cap.warnings))}")
    else:
        lines.append("- No symlink or duplicate warnings found in the top scanned entries.")
    return "\n".join(lines)


def cmd_inventory(args: argparse.Namespace) -> int:
    caps = discover_all()
    print(json.dumps([cap.__dict__ for cap in caps], indent=2, sort_keys=True))
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    task = args.task.strip()
    if not task:
        print("Task description is required for report mode.", file=sys.stderr)
        return 2
    print(render_report(discover_all(), task, args.limit))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    inventory = subparsers.add_parser("inventory", help="Emit full JSON inventory.")
    inventory.set_defaults(func=cmd_inventory)

    report = subparsers.add_parser("report", help="Emit a task-ranked text report.")
    report.add_argument("--task", required=True, help="Task description to match against local capabilities.")
    report.add_argument("--limit", type=int, default=8, help="Maximum entries per report section.")
    report.set_defaults(func=cmd_report)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
