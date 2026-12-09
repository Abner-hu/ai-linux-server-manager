"""Nuitka onefile builds: MCP stdio server and the credential GUI, separately."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
DIST = ROOT / "dist"

TARGETS = {
    "mcp": {
        "entry": SRC / "linux_mcp_manager" / "__main__.py",
        "filename": "linux-mcp-manager.exe",
        "console": "force",
        "plugins": [],
        "include_modules": [],
        "include_packages": [
            "linux_mcp_manager",
            "mcp",
            "mcp.server",
            "keyring",
            "keyring.backends",
            "paramiko",
            "cryptography",
            "nacl",
            "bcrypt",
        ],
        "nofollow": ["pytest", "nuitka", "pygments", "tkinter", "IPython", "PySide6", "PyQt6"],
    },
    "credentials": {
        "entry": SRC / "linux_mcp_manager" / "credential_gui.py",
        "filename": "linux-mcp-credentials.exe",
        "console": "disable",
        "plugins": ["pyside6"],
        "include_packages": [
            "linux_mcp_manager",
            "keyring",
            "keyring.backends",
            "cryptography",
            "PySide6",
            "shiboken6",
            "qrcode",
        ],
        "include_modules": [],
        "nofollow": ["pytest", "nuitka", "mcp", "paramiko", "pygments", "IPython", "tkinter", "PyQt6"],
    },
}


def _build_one(name: str, mode: str) -> int:
    spec = TARGETS[name]
    entry = spec["entry"]
    if not entry.is_file():
        print(f"Missing entry point: {entry}", file=sys.stderr)
        return 1
    DIST.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-m",
        "nuitka",
        f"--mode={mode}",
        "--assume-yes-for-downloads",
        f"--output-dir={DIST}",
        f"--output-filename={spec['filename']}",
        f"--windows-console-mode={spec['console']}",
    ]
    if os.name == "nt":
        cmd.append("--msvc=latest")
    for plugin in spec["plugins"]:
        cmd.append(f"--enable-plugin={plugin}")
    for package in spec["include_packages"]:
        cmd.append(f"--include-package={package}")
    for module in spec.get("include_modules") or []:
        cmd.append(f"--include-module={module}")
    for skip in spec["nofollow"]:
        cmd.append(f"--nofollow-import-to={skip}")
    cmd.append(str(entry))
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC) + os.pathsep + env.get("PYTHONPATH", "")
    print("Running:", " ".join(cmd), file=sys.stderr)
    completed = subprocess.run(cmd, cwd=ROOT, env=env, check=False)
    if completed.returncode != 0:
        return completed.returncode
    exe = DIST / spec["filename"]
    if mode == "standalone":
        nested = DIST / f"{entry.stem}.dist" / spec["filename"]
        if nested.is_file() and not exe.is_file():
            shutil.copy2(nested, exe)
    if exe.is_file():
        print(f"Built {exe}", file=sys.stderr)
        return 0
    print(f"Nuitka finished but {spec['filename']} was not found under dist/.", file=sys.stderr)
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Package linux-mcp-manager with Nuitka.")
    parser.add_argument("--mode", choices=("onefile", "standalone"), default="onefile")
    parser.add_argument(
        "--target",
        choices=("all", "mcp", "credentials"),
        default="all",
        help="mcp = stdio server exe; credentials = GUI exe; all = both (default).",
    )
    args = parser.parse_args()
    names = ["mcp", "credentials"] if args.target == "all" else [args.target]
    for name in names:
        code = _build_one(name, args.mode)
        if code != 0:
            return code
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
