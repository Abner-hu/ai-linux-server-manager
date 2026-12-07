"""Build a standalone Windows exe for the MCP server with Nuitka."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "src" / "linux_mcp_manager" / "__main__.py"
DIST = ROOT / "dist"


def main() -> int:
    parser = argparse.ArgumentParser(description="Package linux-mcp-manager with Nuitka.")
    parser.add_argument("--mode", choices=("onefile", "standalone"), default="onefile")
    args = parser.parse_args()

    if not ENTRY.is_file():
        print(f"Missing entry point: {ENTRY}", file=sys.stderr)
        return 1

    DIST.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        "-m",
        "nuitka",
        f"--mode={args.mode}",
        "--assume-yes-for-downloads",
        f"--output-dir={DIST}",
        "--output-filename=linux-mcp-manager.exe",
        "--windows-console-mode=force",
    ]
    if os.name == "nt":
        cmd.append("--msvc=latest")
    cmd.extend([
        "--include-package=linux_mcp_manager",
        "--include-package=mcp",
        "--include-package=mcp.server",
        "--include-package=keyring",
        "--include-package=keyring.backends",
        "--include-package=paramiko",
        "--include-package=cryptography",
        "--include-package=nacl",
        "--include-package=bcrypt",
        "--nofollow-import-to=pytest",
        "--nofollow-import-to=nuitka",
        "--nofollow-import-to=pygments",
        "--nofollow-import-to=tkinter",
        "--nofollow-import-to=IPython",
        str(ENTRY),
    ])
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    print("Running:", " ".join(cmd), file=sys.stderr)
    completed = subprocess.run(cmd, cwd=ROOT, env=env, check=False)
    if completed.returncode != 0:
        return completed.returncode
    exe = DIST / "linux-mcp-manager.exe"
    if args.mode == "standalone":
        nested = DIST / "linux_mcp_manager.dist" / "linux-mcp-manager.exe"
        if nested.is_file() and not exe.is_file():
            shutil.copy2(nested, exe)
    if exe.is_file():
        print(f"Built {exe}", file=sys.stderr)
        return 0
    print("Nuitka finished but linux-mcp-manager.exe was not found under dist/.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
