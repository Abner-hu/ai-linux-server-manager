from __future__ import annotations

import json

import pytest

from linux_mcp_manager.otp import (
    PERIOD_SECONDS,
    SUDO_GRACE_SECONDS,
    InvalidVerificationCode,
    current_code,
    display_state,
    gate_ssh,
    looks_like_privilege,
    verify_code,
)
from linux_mcp_manager.paths import ops_log_path


def test_code_is_six_digits_and_stable_inside_window():
    at = PERIOD_SECONDS * 100 + 10
    code = current_code(at)
    assert len(code) == 6 and code.isdigit()
    assert current_code(at + 60) == code
    assert current_code(at + PERIOD_SECONDS) != code


def test_verify_accepts_current_and_previous_window():
    at = PERIOD_SECONDS * 50 + 5
    code = current_code(at)
    assert verify_code(code, at=at)
    assert verify_code(code, at=at + PERIOD_SECONDS - 1)
    assert not verify_code("000000", at=at)
    assert not verify_code(None, at=at)


def test_display_state_counts_down():
    at = PERIOD_SECONDS * 3 + 20
    state = display_state(at)
    assert state["code"] == current_code(at)
    assert state["seconds_remaining"] == PERIOD_SECONDS - 20
    assert state["period_seconds"] == 180


@pytest.mark.parametrize(
    "username,command,expected",
    [
        ("debian", "uptime", False),
        ("root", "uptime", True),
        ("debian", "sudo apt update", True),
        ("debian", "su -", True),
        ("debian", "echo sudo", False),
    ],
)
def test_privilege_detection(username, command, expected):
    assert looks_like_privilege(username, command) is expected


def test_ssh_login_prompts_without_code():
    prompt = gate_ssh(
        verification_code=None,
        credential_name="titan",
        username="debian",
        command="uptime",
        at=1000,
    )
    assert prompt is not None
    assert prompt["needs_verification_code"] is True
    assert prompt["reason"] == "ssh_login"
    assert "verification_code" in prompt["prompt"]


def test_ssh_login_rejects_bad_code():
    with pytest.raises(InvalidVerificationCode, match="invalid or expired"):
        gate_ssh(
            verification_code="111111",
            credential_name="titan",
            username="debian",
            at=2000,
        )


def test_ssh_login_accepts_current_code():
    at = 4000
    assert (
        gate_ssh(
            verification_code=current_code(at),
            credential_name="titan",
            username="debian",
            command="uname -a",
            at=at,
        )
        is None
    )


def test_sudo_prompts_then_grace(isolated_vault):
    at = 10_000
    prompt = gate_ssh(
        verification_code=None,
        credential_name="titan",
        username="debian",
        command="sudo whoami",
        at=at,
    )
    assert prompt is not None
    assert prompt["reason"] == "sudo"
    assert (
        gate_ssh(
            verification_code=current_code(at),
            credential_name="titan",
            username="debian",
            command="sudo whoami",
            at=at,
        )
        is None
    )
    assert (
        gate_ssh(
            verification_code=None,
            credential_name="titan",
            username="debian",
            command="sudo id",
            at=at + 60,
        )
        is None
    )
    later = gate_ssh(
        verification_code=None,
        credential_name="titan",
        username="debian",
        command="sudo id",
        at=at + SUDO_GRACE_SECONDS + 1,
    )
    assert later is not None
    assert later["reason"] == "sudo"


def test_ssh_login_still_requires_code_during_sudo_grace(isolated_vault):
    at = 20_000
    assert (
        gate_ssh(
            verification_code=current_code(at),
            credential_name="titan",
            username="debian",
            command="sudo whoami",
            at=at,
        )
        is None
    )
    prompt = gate_ssh(
        verification_code=None,
        credential_name="titan",
        username="debian",
        command="uptime",
        at=at + 30,
    )
    assert prompt is not None
    assert prompt["reason"] == "ssh_login"


def test_otp_not_written_to_ops_log(isolated_vault):
    at = 12_000
    code = current_code(at)
    gate_ssh(
        verification_code=code,
        credential_name="titan",
        username="debian",
        at=at,
    )
    text = ops_log_path().read_text(encoding="utf-8")
    assert code not in text
    payload = json.loads(text.strip().splitlines()[-1])
    assert payload["action"] == "accepted"
    assert "verification_code" not in payload
