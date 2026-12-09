"""python -m linux_mcp_manager  — stdio MCP server, or vault CLI subcommands."""

from __future__ import annotations

import sys

from linux_mcp_manager.cli import main as cli_main
from linux_mcp_manager.server import run


def main() -> None:
    if len(sys.argv) > 1:
        raise SystemExit(cli_main(sys.argv[1:]))
    run()


if __name__ == "__main__":
    main()
