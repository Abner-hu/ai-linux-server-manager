"""Add/update vault credentials without importing Qt. Secrets are never logged."""

from __future__ import annotations

import logging
from typing import Any

from linux_mcp_manager.vault import Vault

log = logging.getLogger("linux_mcp_manager.credential_ops")


def save_credential(
    *,
    name: str,
    host: str,
    username: str,
    port: int = 22,
    password: str | None = None,
    key_path: str | None = None,
    passphrase: str | None = None,
    vault: Vault | None = None,
) -> dict[str, Any]:
    """Add or update a named credential. Empty secret fields are left unchanged on update."""
    vault = vault or Vault()
    name = (name or "").strip()
    host = (host or "").strip()
    username = (username or "").strip()
    password = password or None
    key_path = (key_path or "").strip() or None
    passphrase = passphrase or None
    existing = {item["name"] for item in vault.list_credentials()}
    if name in existing:
        public = vault.update(
            name=name,
            host=host or None,
            username=username or None,
            port=port,
            password=password,
            private_key_path=key_path,
            passphrase=passphrase,
        )
        log.info("Updated credential %s", name)
        return public
    public = vault.add(
        name=name,
        host=host,
        username=username,
        port=port,
        password=password,
        private_key_path=key_path,
        passphrase=passphrase,
    )
    log.info("Added credential %s", name)
    return public


TABLE_COLUMNS = (
    "name",
    "host",
    "port",
    "username",
    "auth_type",
    "has_password",
    "has_private_key",
    "has_passphrase",
)


def table_rows(vault: Vault | None = None) -> list[dict[str, Any]]:
    """Metadata for the credential table. Secret values are never included."""
    vault = vault or Vault()
    rows = []
    for item in vault.list_credentials():
        rows.append({key: item.get(key) for key in TABLE_COLUMNS})
    return rows


def public_summary(public: dict[str, Any]) -> str:
    auth = public.get("auth_type") or "unknown"
    return (
        f"Saved {public.get('name')!r} → {public.get('username')}@{public.get('host')}:"
        f"{public.get('port')} ({auth}); secrets encrypted at rest"
    )
