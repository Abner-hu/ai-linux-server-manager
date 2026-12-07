"""python -m linux_mcp_manager  — stdio MCP server entry point."""

from __future__ import annotations

from linux_mcp_manager.server import run


def main() -> None:
    run()


if __name__ == "__main__":
    main()
