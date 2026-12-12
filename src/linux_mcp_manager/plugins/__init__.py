"""Loadable protocol plugins (SSH, Telnet, …)."""

from linux_mcp_manager.plugins.base import ProtocolError, ProtocolPlugin
from linux_mcp_manager.plugins.registry import (
    available_plugins,
    iter_enabled,
    list_plugin_states,
    set_plugin_enabled,
)

__all__ = [
    "ProtocolError",
    "ProtocolPlugin",
    "available_plugins",
    "iter_enabled",
    "list_plugin_states",
    "set_plugin_enabled",
]
