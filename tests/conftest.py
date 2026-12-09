from __future__ import annotations

import pytest

from linux_mcp_manager.key_store import reset_key_store_cache
from linux_mcp_manager.totp import reset_totp_cache


@pytest.fixture(autouse=True)
def isolated_vault(tmp_path, monkeypatch):
    monkeypatch.setenv("LINUX_MCP_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LINUX_MCP_KEY_STORE", "memory")
    monkeypatch.delenv("LINUX_MCP_VAULT_PASSPHRASE", raising=False)
    monkeypatch.delenv("LINUX_MCP_TOTP_SECRET", raising=False)
    monkeypatch.delenv("LINUX_MCP_OTP_SECRET", raising=False)
    reset_key_store_cache()
    reset_totp_cache()
    yield tmp_path
    reset_key_store_cache()
    reset_totp_cache()
