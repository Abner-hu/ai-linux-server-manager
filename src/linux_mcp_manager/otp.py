"""3-minute verification codes for SSH/sudo. The code itself is never logged."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
from pathlib import Path
from typing import Any, Literal

from linux_mcp_manager.audit import record_event
from linux_mcp_manager.paths import data_dir

PERIOD_SECONDS = 180
CODE_DIGITS = 6
SUDO_GRACE_SECONDS = 300
KEYRING_SERVICE = "linux-mcp-manager"
KEYRING_USER = "otp-secret"

PROMPT_SSH = (
    "SSH login requires the current 6-digit verification code from the Qt credential window "
    "(it refreshes every 3 minutes). Retry this tool with verification_code set to that code."
)
PROMPT_SUDO = (
    "This action needs root or sudo. Read the current 6-digit verification code from the "
    "Qt credential window (refreshes every 3 minutes) and retry with verification_code."
)

_secret: bytes | None = None


class InvalidVerificationCode(Exception):
    """Wrong or expired code. Message must not include the expected value."""


def now() -> float:
    return time.time()


def reset_otp_cache() -> None:
    global _secret
    _secret = None


def period_start(at: float | None = None) -> int:
    stamp = at if at is not None else now()
    return int(stamp // PERIOD_SECONDS)


def seconds_remaining(at: float | None = None) -> int:
    stamp = at if at is not None else now()
    elapsed = int(stamp) % PERIOD_SECONDS
    return PERIOD_SECONDS - elapsed


def current_code(at: float | None = None) -> str:
    return _code_for_counter(period_start(at))


def display_state(at: float | None = None) -> dict[str, Any]:
    stamp = at if at is not None else now()
    return {
        "code": current_code(stamp),
        "seconds_remaining": seconds_remaining(stamp),
        "period_seconds": PERIOD_SECONDS,
    }


def verify_code(code: str | None, at: float | None = None) -> bool:
    offered = (code or "").strip()
    if len(offered) != CODE_DIGITS or not offered.isdigit():
        return False
    stamp = at if at is not None else now()
    counter = period_start(stamp)
    for offset in (0, -1):
        if hmac.compare_digest(offered, _code_for_counter(counter + offset)):
            return True
    return False


def looks_like_privilege(username: str | None, command: str | None = None) -> bool:
    if (username or "").strip() == "root":
        return True
    text = (command or "").strip()
    if not text:
        return False
    first = text.split()[0]
    if first in {"sudo", "su"}:
        return True
    if text.startswith("sudo ") or text.startswith("su "):
        return True
    return False


def sudo_grace_active(credential_name: str, at: float | None = None) -> bool:
    stamp = at if at is not None else now()
    until = _grace_map().get(credential_name, 0)
    return stamp < float(until)


def mark_sudo_ok(credential_name: str, at: float | None = None) -> None:
    stamp = at if at is not None else now()
    data = _grace_map()
    data[credential_name] = stamp + SUDO_GRACE_SECONDS
    _write_grace(data)


def gate_ssh(
    *,
    verification_code: str | None,
    credential_name: str,
    username: str | None,
    command: str | None = None,
    at: float | None = None,
) -> dict[str, Any] | None:
    """Return a prompt dict if the AI must collect a code; None if the call may proceed.

    SSH login always needs the current code. Root/sudo needs the code unless a
    successful sudo-with-code happened in the last five minutes.
    """
    privileged = looks_like_privilege(username, command)
    if privileged and sudo_grace_active(credential_name, at=at):
        record_event("otp", "sudo_grace", credential_name=credential_name, ok=True)
        return None
    reason: Literal["ssh_login", "sudo"] = "sudo" if privileged else "ssh_login"
    prompt = PROMPT_SUDO if privileged else PROMPT_SSH
    offered = (verification_code or "").strip()
    if not offered:
        record_event("otp", "required", reason=reason, credential_name=credential_name)
        return {
            "ok": False,
            "needs_verification_code": True,
            "reason": reason,
            "prompt": prompt,
        }
    if not verify_code(offered, at=at):
        record_event("otp", "rejected", reason=reason, credential_name=credential_name)
        raise InvalidVerificationCode(
            "Verification code is invalid or expired. Read the current code from the credential window."
        )
    record_event("otp", "accepted", reason=reason, credential_name=credential_name)
    if privileged:
        mark_sudo_ok(credential_name, at=at)
    return None


def get_secret() -> bytes:
    global _secret
    if _secret is not None:
        return _secret
    env = os.environ.get("LINUX_MCP_OTP_SECRET", "").strip()
    if env:
        _secret = bytes.fromhex(env) if all(ch in "0123456789abcdefABCDEF" for ch in env) else env.encode("utf-8")
        if len(_secret) < 16:
            _secret = hashlib.sha256(_secret).digest()
        return _secret
    _secret = _load_or_create_secret()
    return _secret


def _code_for_counter(counter: int) -> str:
    digest = hmac.new(get_secret(), int(counter).to_bytes(8, "big"), hashlib.sha256).digest()
    offset = digest[-1] & 0x0F
    number = int.from_bytes(digest[offset : offset + 4], "big") & 0x7FFFFFFF
    return f"{number % (10 ** CODE_DIGITS):0{CODE_DIGITS}d}"


def _grace_path() -> Path:
    return data_dir() / "sudo_grace.json"


def _grace_map() -> dict[str, float]:
    path = _grace_path()
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    out: dict[str, float] = {}
    for key, value in raw.items():
        try:
            out[str(key)] = float(value)
        except (TypeError, ValueError):
            continue
    return out


def _write_grace(data: dict[str, float]) -> None:
    path = _grace_path()
    path.write_text(json.dumps(data), encoding="utf-8")


def _load_or_create_secret() -> bytes:
    try:
        import keyring

        stored = keyring.get_password(KEYRING_SERVICE, KEYRING_USER)
        if stored:
            return bytes.fromhex(stored)
        secret = os.urandom(32)
        keyring.set_password(KEYRING_SERVICE, KEYRING_USER, secret.hex())
        return secret
    except Exception:
        path = data_dir() / "otp.secret"
        if path.exists():
            return path.read_bytes()
        secret = os.urandom(32)
        path.write_bytes(secret)
        try:
            path.chmod(0o600)
        except OSError:
            pass
        return secret
