#!/usr/bin/env python3
"""Install this plugin into the local SmokeyP marketplace using symlinks."""

from __future__ import annotations

import json
from pathlib import Path


PLUGIN_ROOT = Path(__file__).resolve().parent.parent
PLUGIN_NAME = "smokeyp-whats-available"
MARKET_NAME = "smokeyp-local-market"
HOME = Path.home()
MARKETPLACE = HOME / ".agents" / "plugins" / "marketplace.json"
MARKET_PLUGIN_DIR = HOME / ".agents" / "plugins" / "plugins"
CACHE_VERSION_DIR = HOME / ".codex" / "plugins" / "cache" / MARKET_NAME / PLUGIN_NAME / "0.1.0"
CONFIG = HOME / ".codex" / "config.toml"


def load_marketplace() -> dict:
    if MARKETPLACE.exists():
        return json.loads(MARKETPLACE.read_text(encoding="utf-8"))
    return {
        "name": MARKET_NAME,
        "interface": {"displayName": "SmokeyP Local Market"},
        "plugins": [],
    }


def install_marketplace_entry() -> None:
    MARKETPLACE.parent.mkdir(parents=True, exist_ok=True)
    data = load_marketplace()
    data.setdefault("name", MARKET_NAME)
    data.setdefault("interface", {"displayName": "SmokeyP Local Market"})
    plugins = data.setdefault("plugins", [])
    entry = {
        "name": PLUGIN_NAME,
        "source": {
            "source": "local",
            "path": f"./plugins/{PLUGIN_NAME}",
        },
        "policy": {
            "installation": "AVAILABLE",
            "authentication": "ON_INSTALL",
        },
        "category": "Productivity",
    }
    for index, existing in enumerate(plugins):
        if existing.get("name") == PLUGIN_NAME:
            plugins[index] = entry
            break
    else:
        plugins.append(entry)
    MARKETPLACE.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def replace_symlink(link: Path, target: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.is_symlink() or link.exists():
        if link.resolve() == target.resolve():
            return
        raise SystemExit(f"Refusing to replace existing non-matching path: {link}")
    link.symlink_to(target, target_is_directory=True)


def install_links() -> None:
    replace_symlink(MARKET_PLUGIN_DIR / PLUGIN_NAME, PLUGIN_ROOT)
    replace_symlink(CACHE_VERSION_DIR, PLUGIN_ROOT)


def install_config_entry() -> None:
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    text = CONFIG.read_text(encoding="utf-8") if CONFIG.exists() else ""
    header = f'[plugins."{PLUGIN_NAME}@{MARKET_NAME}"]'
    if header in text:
        lines = text.splitlines()
        for index, line in enumerate(lines):
            if line.strip() == header:
                if index + 1 < len(lines) and lines[index + 1].startswith("enabled ="):
                    lines[index + 1] = "enabled = true"
                else:
                    lines.insert(index + 1, "enabled = true")
                break
        CONFIG.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
        return
    separator = "\n\n" if text and not text.endswith("\n\n") else ""
    CONFIG.write_text(
        text.rstrip() + separator + f'{header}\nenabled = true\n',
        encoding="utf-8",
    )


def main() -> int:
    install_marketplace_entry()
    install_links()
    install_config_entry()
    print(f"Installed {PLUGIN_NAME} into {MARKET_NAME}")
    print(f"Marketplace: {MARKETPLACE}")
    print(f"Live source: {PLUGIN_ROOT}")
    print(f"Cache link: {CACHE_VERSION_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
