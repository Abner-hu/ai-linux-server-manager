"""Shared MCP helpers for protocol plugins. Never prints secrets."""

from __future__ import annotations

import logging
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

from linux_mcp_manager.plugins.base import ProtocolError
from linux_mcp_manager.ssh_ops import SshError
from linux_mcp_manager.totp import InvalidTotp, gate_totp
from linux_mcp_manager.vault import Vault, VaultError

log = logging.getLogger("linux_mcp_manager")


def get_vault() -> Vault:
    return Vault()


def raise_tool(exc: BaseException) -> None:
    if isinstance(exc, InvalidTotp):
        raise ToolError(str(exc)) from None
    if isinstance(exc, (VaultError, SshError, ProtocolError, ToolError)):
        raise ToolError(str(exc)) from None
    log.exception("Internal error")
    raise ToolError(f"Internal error: {type(exc).__name__}") from None


def gated_record(
    credential_name: str,
    totp: str | None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    prompt = gate_totp(totp, credential_name=credential_name)
    if prompt:
        return None, prompt
    return get_vault().get_record(credential_name), None
