from __future__ import annotations

import json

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
