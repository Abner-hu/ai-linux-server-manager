"""Discover and enable protocol plugins. State file contains no secrets."""

from __future__ import annotations

import json
import logging
from typing import Any

from linux_mcp_manager.paths import plugins_state_path
from linux_mcp_manager.plugins.base import ProtocolPlugin
from linux_mcp_manager.plugins.ssh import SshPlugin
from linux_mcp_manager.plugins.telnet import TelnetPlugin
from linux_mcp_manager.vault import VaultError

log = logging.getLogger("linux_mcp_manager.plugins")

PLUGIN_CLASSES: tuple[type[ProtocolPlugin], ...] = (SshPlugin, TelnetPlugin)


def available_plugins() -> list[ProtocolPlugin]:
    return [cls() for cls in PLUGIN_CLASSES]


def _default_enabled() -> dict[str, bool]:
    return {plugin.id: plugin.default_enabled for plugin in available_plugins()}


def load_enabled_map() -> dict[str, bool]:
    enabled = _default_enabled()
    path = plugins_state_path()
    if not path.exists():
        return enabled
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        log.info("Plugin state file is unreadable; using defaults.")
        return enabled
    stored = data.get("enabled") if isinstance(data, dict) else None
    if not isinstance(stored, dict):
        return enabled
    known = {plugin.id for plugin in available_plugins()}
    for key, value in stored.items():
        if key in known and isinstance(value, bool):
            enabled[key] = value
    return enabled


def save_enabled_map(enabled: dict[str, bool]) -> dict[str, bool]:
    known = {plugin.id for plugin in available_plugins()}
    cleaned = {key: bool(value) for key, value in enabled.items() if key in known}
    merged = _default_enabled()
    merged.update(cleaned)
    path = plugins_state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"enabled": merged}, indent=2), encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return merged


def set_plugin_enabled(plugin_id: str, enabled: bool) -> dict[str, Any]:
    known = {plugin.id: plugin for plugin in available_plugins()}
    if plugin_id not in known:
        raise VaultError(f"Unknown plugin {plugin_id!r}.")
    current = load_enabled_map()
    current[plugin_id] = bool(enabled)
    saved = save_enabled_map(current)
    plugin = known[plugin_id]
    return plugin.public_info(saved[plugin_id])


def list_plugin_states() -> list[dict[str, Any]]:
    enabled = load_enabled_map()
    return [plugin.public_info(enabled.get(plugin.id, plugin.default_enabled)) for plugin in available_plugins()]


def iter_enabled() -> list[ProtocolPlugin]:
    enabled = load_enabled_map()
    return [plugin for plugin in available_plugins() if enabled.get(plugin.id, plugin.default_enabled)]
