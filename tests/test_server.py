from __future__ import annotations

import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from linux_mcp_manager.server import create_server
from linux_mcp_manager.vault import Vault


EXPECTED_TOOLS = {
    "vault_status",
    "credentials_add",
    "credentials_list",
    "credentials_update",
    "credentials_delete",
    "ssh_test",
    "ssh_run",
    "linux_processes",
    "linux_services",
    "linux_disk",
    "linux_memory",
    "linux_read_file",
}


def test_server_registers_tools():
    server = create_server()
    names = {tool.name for tool in server._tool_manager.list_tools()}
    assert EXPECTED_TOOLS <= names


def test_import_does_not_write_stdout(capsys):
    create_server()
    captured = capsys.readouterr()
    assert captured.out == ""


def test_credentials_tools_roundtrip_without_secrets():
    vault = Vault()
    public = vault.add(name="lab", host="127.0.0.1", username="lab", password="lab-password-value")
    dumped = json.dumps(public)
    assert "lab-password-value" not in dumped
    listed = json.dumps(vault.list_credentials())
    assert "lab-password-value" not in listed


def _structured(result) -> dict:
    payload = result.structured_content
    assert isinstance(payload, dict)
    return payload


@pytest.mark.anyio
async def test_vault_status_includes_otp_metadata():
    server = create_server()
    payload = _structured(await server.call_tool("vault_status", {}))
    assert payload["otp_period_seconds"] == 180
    assert payload["otp_digits"] == 6


@pytest.mark.anyio
async def test_ssh_test_prompts_for_verification_code(isolated_vault):
    Vault().add(name="lab", host="127.0.0.1", username="lab", password="lab-password-value")
    server = create_server()
    payload = _structured(await server.call_tool("ssh_test", {"credential_name": "lab"}))
    assert payload["ok"] is False
    assert payload["needs_verification_code"] is True
    assert payload["reason"] == "ssh_login"
    dumped = json.dumps(payload)
    assert "lab-password-value" not in dumped


@pytest.mark.anyio
async def test_ssh_run_sudo_prompts_for_code(isolated_vault):
    Vault().add(name="lab", host="127.0.0.1", username="lab", password="lab-password-value")
    server = create_server()
    payload = _structured(
        await server.call_tool("ssh_run", {"credential_name": "lab", "command": "sudo whoami"})
    )
    assert payload["needs_verification_code"] is True
    assert payload["reason"] == "sudo"


@pytest.mark.anyio
async def test_ssh_test_rejects_bad_code(isolated_vault):
    Vault().add(name="lab", host="127.0.0.1", username="lab", password="lab-password-value")
    server = create_server()
    with pytest.raises(ToolError, match="invalid or expired"):
        await server.call_tool(
            "ssh_test",
            {"credential_name": "lab", "verification_code": "000000"},
        )
