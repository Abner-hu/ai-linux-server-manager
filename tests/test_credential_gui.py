from __future__ import annotations

import json

import pytest

from linux_mcp_manager.credential_ops import public_summary, save_credential
from linux_mcp_manager.vault import Vault, VaultError


SECRET = "gui-secret-password-xyz"


def test_gui_save_add_and_update_never_exposes_secret(isolated_vault):
    vault = Vault()
    added = save_credential(
        name="lan65",
        host="192.168.65.100",
        username="debian",
        password=SECRET,
        vault=vault,
    )
    dumped = json.dumps(added)
    assert SECRET not in dumped
    assert added["has_password"] is True
    assert "gui-secret" not in public_summary(added)

    updated = save_credential(
        name="lan65",
        host="192.168.65.100",
        username="debian",
        port=22,
        password="another-gui-secret-password",
        vault=vault,
    )
    assert "another-gui-secret-password" not in json.dumps(updated)
    listed = vault.list_credentials()
    assert listed[0]["host"] == "192.168.65.100"
    raw = (isolated_vault / "credentials.vault").read_bytes()
    assert SECRET.encode() not in raw
    assert b"another-gui-secret-password" not in raw


def test_gui_update_keeps_password_when_blank(isolated_vault):
    vault = Vault()
    save_credential(name="a", host="h1", username="u", password=SECRET, vault=vault)
    save_credential(name="a", host="h2", username="u", password=None, vault=vault)
    stored = vault.get_record("a")
    assert stored["host"] == "h2"
    assert stored["password"] == SECRET


def test_gui_add_requires_secret(isolated_vault):
    vault = Vault()
    with pytest.raises(VaultError):
        save_credential(name="empty", host="h", username="u", vault=vault)
