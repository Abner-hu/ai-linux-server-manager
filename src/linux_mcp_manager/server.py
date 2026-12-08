"""Stdio MCP server. Tool results never include vault secret values."""

from __future__ import annotations

import logging
import sys
from typing import Any

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations

from linux_mcp_manager import __version__
from linux_mcp_manager.otp import InvalidVerificationCode, PERIOD_SECONDS, gate_ssh
from linux_mcp_manager.ssh_ops import (
    SshError,
    disk_usage,
    list_processes,
    list_services,
    memory_usage,
    read_file,
    run_command,
    test_connection,
)
from linux_mcp_manager.vault import Vault, VaultError

log = logging.getLogger("linux_mcp_manager")

INSTRUCTIONS = """
Linux MCP Manager talks to Linux hosts over SSH using named credentials stored in a
local encrypted vault. Never put passwords, private keys, or passphrases in MCP client
config, chat responses, or logs.

Use credentials_add to store a secret once, then pass credential_name to SSH tools.
SSH login tools require verification_code: the current 6-digit code from the Qt
credential window (refreshes every 3 minutes). If a tool returns needs_verification_code,
ask the user for the code on screen and retry. Root/sudo also needs that code unless a
successful sudo with the code happened in the last five minutes.
credentials_list and vault_status return metadata only — they never include secret values.
Do not echo passwords, keys, passphrases, or verification codes.
""".strip()


def get_vault() -> Vault:
    return Vault()


def _ok(payload: dict[str, Any]) -> dict[str, Any]:
    return payload


def _raise(exc: BaseException) -> None:
    if isinstance(exc, InvalidVerificationCode):
        raise ToolError(str(exc)) from None
    if isinstance(exc, (VaultError, SshError, ToolError)):
        raise ToolError(str(exc)) from None
    log.exception("Internal error")
    raise ToolError(f"Internal error: {type(exc).__name__}") from None


def _gated_record(
    credential_name: str,
    verification_code: str | None,
    command: str | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    record = get_vault().get_record(credential_name)
    prompt = gate_ssh(
        verification_code=verification_code,
        credential_name=credential_name,
        username=str(record.get("username") or ""),
        command=command,
    )
    if prompt:
        return None, prompt
    return record, None


def create_server() -> MCPServer:
    mcp = MCPServer(
        "linux-mcp-manager",
        version=__version__,
        instructions=INSTRUCTIONS,
        log_level="WARNING",
    )

    @mcp.tool(
        name="vault_status",
        description="Show vault location, key backend, and credential names. Never returns secret values.",
        annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False),
    )
    def vault_status() -> dict[str, Any]:
        try:
            status = get_vault().status()
            status["otp_period_seconds"] = PERIOD_SECONDS
            status["otp_digits"] = 6
            return _ok(status)
        except Exception as exc:  # noqa: BLE001
            _raise(exc)
            raise

    @mcp.tool(
        name="credentials_list",
        description="List named credentials (host, user, auth type). Secret values are never returned.",
        annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False),
    )
    def credentials_list() -> dict[str, Any]:
        try:
            items = get_vault().list_credentials()
            return {"credentials": items, "count": len(items)}
        except Exception as exc:  # noqa: BLE001
            _raise(exc)
            raise

    @mcp.tool(
        name="credentials_add",
        description=(
            "Store a named SSH credential in the encrypted vault. "
            "Provide a password or a private key (inline or imported from private_key_path). "
            "The stored secret is never returned."
        ),
        annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False),
    )
    def credentials_add(
        name: str,
        host: str,
        username: str,
        port: int = 22,
        password: str | None = None,
        private_key: str | None = None,
        private_key_path: str | None = None,
        passphrase: str | None = None,
    ) -> dict[str, Any]:
        try:
            return get_vault().add(
                name=name,
                host=host,
                username=username,
                port=port,
                password=password,
                private_key=private_key,
                private_key_path=private_key_path,
                passphrase=passphrase,
            )
        except Exception as exc:  # noqa: BLE001
            _raise(exc)
            raise

    @mcp.tool(
        name="credentials_update",
        description=(
            "Update a named credential. Omitted secret fields are left unchanged. "
            "Updated secrets are never returned."
        ),
        annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False),
    )
    def credentials_update(
        name: str,
        host: str | None = None,
        username: str | None = None,
        port: int | None = None,
        password: str | None = None,
        private_key: str | None = None,
        private_key_path: str | None = None,
        passphrase: str | None = None,
        clear_password: bool = False,
        clear_private_key: bool = False,
        clear_passphrase: bool = False,
    ) -> dict[str, Any]:
        try:
            return get_vault().update(
                name=name,
                host=host,
                username=username,
                port=port,
                password=password,
                private_key=private_key,
                private_key_path=private_key_path,
                passphrase=passphrase,
                clear_password=clear_password,
                clear_private_key=clear_private_key,
                clear_passphrase=clear_passphrase,
            )
        except Exception as exc:  # noqa: BLE001
            _raise(exc)
            raise

    @mcp.tool(
        name="credentials_delete",
        description="Delete a named credential from the vault. The secret is not returned.",
        annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=False, idempotentHint=True),
    )
    def credentials_delete(name: str) -> dict[str, Any]:
        try:
            return get_vault().delete(name)
        except Exception as exc:  # noqa: BLE001
            _raise(exc)
            raise

    @mcp.tool(
        name="ssh_test",
        description="Connect with a stored credential. Requires verification_code from the credential window. No secrets.",
        annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True),
    )
    def ssh_test(credential_name: str, verification_code: str | None = None) -> dict[str, Any]:
        try:
            record, prompt = _gated_record(credential_name, verification_code)
            if prompt:
                return prompt
            assert record is not None
            return test_connection(record)
        except Exception as exc:  # noqa: BLE001
            _raise(exc)
            raise

    @mcp.tool(
        name="ssh_run",
        description="Run a command on the Linux host. Requires verification_code. Root/sudo returns a prompt for the current code unless sudo was verified in the last 5 minutes.",
        annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=True),
    )
    def ssh_run(
        credential_name: str,
        command: str,
        timeout_seconds: int = 20,
        verification_code: str | None = None,
    ) -> dict[str, Any]:
        try:
            timeout = max(1, min(int(timeout_seconds), 120))
            record, prompt = _gated_record(credential_name, verification_code, command=command)
            if prompt:
                return prompt
            assert record is not None
            return run_command(record, command, timeout=timeout)
        except Exception as exc:  # noqa: BLE001
            _raise(exc)
            raise

    @mcp.tool(
        name="linux_processes",
        description="List top processes on the host (ps aux). Uses stored credential_name.",
        annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True),
    )
    def linux_processes(credential_name: str, verification_code: str | None = None) -> dict[str, Any]:
        try:
            record, prompt = _gated_record(credential_name, verification_code)
            if prompt:
                return prompt
            assert record is not None
            return list_processes(record)
        except Exception as exc:  # noqa: BLE001
            _raise(exc)
            raise

    @mcp.tool(
        name="linux_services",
        description="List running services (systemctl, with service --status-all fallback).",
        annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True),
    )
    def linux_services(credential_name: str, verification_code: str | None = None) -> dict[str, Any]:
        try:
            record, prompt = _gated_record(credential_name, verification_code)
            if prompt:
                return prompt
            assert record is not None
            return list_services(record)
        except Exception as exc:  # noqa: BLE001
            _raise(exc)
            raise

    @mcp.tool(
        name="linux_disk",
        description="Show disk usage (df -hT) on the host identified by credential_name.",
        annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True),
    )
    def linux_disk(credential_name: str, verification_code: str | None = None) -> dict[str, Any]:
        try:
            record, prompt = _gated_record(credential_name, verification_code)
            if prompt:
                return prompt
            assert record is not None
            return disk_usage(record)
        except Exception as exc:  # noqa: BLE001
            _raise(exc)
            raise

    @mcp.tool(
        name="linux_memory",
        description="Show memory usage (free -h and /proc/meminfo) on the host identified by credential_name.",
        annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True),
    )
    def linux_memory(credential_name: str, verification_code: str | None = None) -> dict[str, Any]:
        try:
            record, prompt = _gated_record(credential_name, verification_code)
            if prompt:
                return prompt
            assert record is not None
            return memory_usage(record)
        except Exception as exc:  # noqa: BLE001
            _raise(exc)
            raise

    @mcp.tool(
        name="linux_read_file",
        description=(
            "Read a small absolute path on the remote host. Refuses shadow files, private keys, "
            "and .ssh private material. Does not dump vault secrets."
        ),
        annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True),
    )
    def linux_read_file(
        credential_name: str,
        path: str,
        verification_code: str | None = None,
    ) -> dict[str, Any]:
        try:
            record, prompt = _gated_record(credential_name, verification_code)
            if prompt:
                return prompt
            assert record is not None
            return read_file(record, path)
        except Exception as exc:  # noqa: BLE001
            _raise(exc)
            raise

    return mcp


def run() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    create_server().run(transport="stdio")
