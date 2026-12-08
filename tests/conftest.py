from __future__ import annotations

import pytest

from linux_mcp_manager.key_store import reset_key_store_cache
from linux_mcp_manager.otp import reset_otp_cache

TEST_OTP_SECRET = "ab" * 16


@pytest.fixture(autouse=True)
def isolated_vault(tmp_path, monkeypatch):
    monkeypatch.setenv("LINUX_MCP_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LINUX_MCP_KEY_STORE", "memory")
    monkeypatch.setenv("LINUX_MCP_OTP_SECRET", TEST_OTP_SECRET)
    monkeypatch.delenv("LINUX_MCP_VAULT_PASSPHRASE", raising=False)
    reset_key_store_cache()
    reset_otp_cache()
    yield tmp_path
    reset_key_store_cache()
    reset_otp_cache()
