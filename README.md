# Linux MCP Manager

Stdio **MCP server** for Linux hosts you already administer. AI clients such as **Cursor** and **Codex** launch it locally. SSH passwords, keys, and passphrases live in **this product’s encrypted vault**, not in chat and not in MCP client config.

## What you get

- Named credentials: **add / list / update / delete**
- SSH: connect/test, run a command, processes, services, disk, memory
- Optional remote file read with blocks for shadow files and private keys
- Encrypted vault at rest; tool results never include secret values
- Optional **Nuitka** builds: MCP stdio exe and a separate **Qt6 (PySide6)** credential-entry exe

## Install (Windows)

Python 3.11+ (this checkout was developed against 3.13).

```powershell
cd C:\Projects\ai-linux-server-manager
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -U pip
pip install -e ".[dev]"
pytest
```

Run as an MCP stdio server (the host should launch this; it waits on stdin):

```powershell
python -m linux_mcp_manager
```

## Credential vault

Secrets are **not** stored in this repo, in `mcp.json`, or in Codex `config.toml`.

| Piece | Where |
| --- | --- |
| Encrypted vault file | `%APPDATA%\linux-mcp-manager\credentials.vault` (Fernet/AES; passwords and keys are never stored as plaintext) |
| Ops log (commands + results, no secrets) | `%APPDATA%\linux-mcp-manager\ops.log` |
| Host keys | `%APPDATA%\linux-mcp-manager\known_hosts` |
| Master key (default) | Windows Credential Manager (`linux-mcp-manager` / `vault-key`) |
| Master key fallback | DPAPI-protected `%APPDATA%\linux-mcp-manager\master.key.dpapi` |

Optional: set **`LINUX_MCP_VAULT_PASSPHRASE`** in your **Windows user environment** if you want a passphrase you control. Do **not** put it in Cursor or Codex MCP config.

SSH/Linux MCP commands and credential-window actions (names, host, user — never passwords) are appended to `ops.log`. When the file exceeds 1 MiB it rotates to `ops.log.1` / `ops.log.2`.

For tests or a disposable directory:

```powershell
$env:LINUX_MCP_DATA_DIR = "C:\Users\<you>\AppData\Local\Temp\linux-mcp-dev"
```

## Add a credential (do this on the laptop)

**Preferred:** run the Qt6 credential window and type there. Do **not** paste passwords into chat.

```powershell
pip install -e ".[gui]"
python -m linux_mcp_manager.credential_gui
```

After Nuitka:

```powershell
C:\Projects\ai-linux-server-manager\dist\linux-mcp-credentials.exe
```

Fill name, host, port, username, and a password and/or key path, then Save. That writes the same encrypted vault the MCP server uses (`%APPDATA%\linux-mcp-manager\`). Password fields are masked. Saved names appear in the list; selecting one loads metadata only (secrets are not shown).

The window also shows a **6-digit verification code** that refreshes every **3 minutes**. MCP SSH tools need this code (`verification_code`). If a tool returns `needs_verification_code`, read the code on this window and retry. Root/`sudo` uses the same code; after a successful sudo with the code, sudo skips the code for **5 minutes**. SSH login still needs the current code. The code is never written to `ops.log`.

CLI (hidden prompt in your own PowerShell) still works:

```powershell
cd C:\Projects\ai-linux-server-manager

# Key auth (this machine already has %USERPROFILE%\.ssh\id_ed25519)
.\.venv\Scripts\python.exe -m linux_mcp_manager add-credential --name lan65 --host 192.168.65.100 --username YOUR_LINUX_USER --key-path $env:USERPROFILE\.ssh\id_ed25519

# Or password auth (the prompt hides what you type)
.\.venv\Scripts\python.exe -m linux_mcp_manager add-credential --name lan65 --host 192.168.65.100 --username YOUR_LINUX_USER
```

Replace `YOUR_LINUX_USER` with the Linux login (`root`, `ubuntu`, …). Then:

```powershell
.\.venv\Scripts\python.exe -m linux_mcp_manager list-credentials
```

Cursor can also call the MCP tool `credentials_add` after this server is enabled in MCP settings. Same fields; still do not put the password in chat.

### Typical first use from an MCP client

1. `credentials_add` with `name`, `host`, `username`, and either `password` or `private_key` / `private_key_path` (the path is read once; the key is stored in the vault).
2. `credentials_list` — metadata only, no secrets.
3. Keep the credential window open so you can read the 6-digit verification code.
4. `ssh_test` with `credential_name` and `verification_code`.
5. `linux_disk`, `linux_memory`, `linux_processes`, `linux_services`, `ssh_run`, or `linux_read_file` — same `verification_code`. Root/`sudo` returns `needs_verification_code` unless sudo was verified in the last 5 minutes.

`credentials_update` / `credentials_delete` change the vault. List and status responses never include passwords, key material, or passphrases.

## Cursor

Copy `mcp.json` (or `.cursor/mcp.json` in this project) into Cursor’s MCP config. Project file: `.cursor/mcp.json`. User-level: `%USERPROFILE%\.cursor\mcp.json`.

Python (after `pip install -e .` in the venv):

```json
{
  "mcpServers": {
    "linux-mcp-manager": {
      "command": "C:\\Projects\\ai-linux-server-manager\\.venv\\Scripts\\python.exe",
      "args": ["-m", "linux_mcp_manager"]
    }
  }
}
```

Nuitka exe (after the build below):

```json
{
  "mcpServers": {
    "linux-mcp-manager": {
      "command": "C:\\Projects\\ai-linux-server-manager\\dist\\linux-mcp-manager.exe",
      "args": []
    }
  }
}
```

Ready-made files: `examples/cursor.mcp.json`, `examples/cursor.mcp.nuitka.json`.

## Codex

Merge a table into `%USERPROFILE%\.codex\config.toml` (or a trusted project `.codex/config.toml`):

```toml
[mcp_servers.linux-mcp-manager]
command = "C:\\Projects\\ai-linux-server-manager\\.venv\\Scripts\\python.exe"
args = ["-m", "linux_mcp_manager"]
startup_timeout_sec = 30
tool_timeout_sec = 90
```

Nuitka exe:

```toml
[mcp_servers.linux-mcp-manager]
command = "C:\\Projects\\ai-linux-server-manager\\dist\\linux-mcp-manager.exe"
args = []
startup_timeout_sec = 60
tool_timeout_sec = 90
```

Ready-made files: `examples/codex.config.toml`, `examples/codex.config.nuitka.toml`.

Other stdio MCP hosts use the same pattern: `command` plus `args`, no secrets in the file.

## Nuitka (standalone Windows exe)

You need a C compiler (Visual Studio Build Tools or a Nuitka-downloaded MinGW). Then:

```powershell
cd C:\Projects\ai-linux-server-manager
.\scripts\build_nuitka.ps1
```

Equivalent:

```powershell
pip install -e ".[build]"
python scripts\build_nuitka.py
```

Two onefile binaries (built separately):

| Exe | Role |
| --- | --- |
| `dist\linux-mcp-manager.exe` | Stdio MCP server for Cursor/Codex (console) |
| `dist\linux-mcp-credentials.exe` | Qt6 (PySide6) credential window (no console). Type name/host/user/password or key path. Same vault. |

Build only one:

```powershell
python scripts\build_nuitka.py --target credentials
python scripts\build_nuitka.py --target mcp
```

First compile is slow. First launch of a onefile build unpacks; give Codex `startup_timeout_sec = 60` for the MCP exe.

Folder form instead of a single file:

```powershell
python scripts\build_nuitka.py --mode standalone
```

## Tools

| Tool | Role |
| --- | --- |
| `vault_status` | Vault path, key backend, credential names |
| `credentials_add` | Store a named SSH credential |
| `credentials_list` | Metadata only |
| `credentials_update` | Change host/user/secret fields; secrets not returned |
| `credentials_delete` | Remove a named credential |
| `ssh_test` | Connect; requires `verification_code` from the credential window |
| `ssh_run` | Run a command; requires `verification_code`. Root/sudo prompts for the code unless sudo was verified in the last 5 minutes |
| `linux_processes` | `ps aux` (requires `verification_code`) |
| `linux_services` | `systemctl` or `service --status-all` (requires `verification_code`) |
| `linux_disk` | `df -hT` (requires `verification_code`) |
| `linux_memory` | `free -h` / `/proc/meminfo` (requires `verification_code`) |
| `linux_read_file` | Small absolute paths; blocks private keys and shadow files (requires `verification_code`) |

## Verification code (OTP)

The Qt6 credential window shows a **6-digit code** that refreshes every **3 minutes** (countdown on screen). The MCP server and the window share the same secret (Windows Credential Manager `otp-secret`, or `LINUX_MCP_OTP_SECRET` in the user environment — never in MCP client config).

| Rule | Behavior |
| --- | --- |
| SSH with a stored credential | The AI must pass the **current** code as `verification_code`. Missing code → tool result `{ok: false, needs_verification_code: true, reason: "ssh_login", prompt: ...}`. Wrong/expired code → tool error. |
| Root or `sudo` | Same prompt with `reason: "sudo"` so the user can read the window and the AI can retry. |
| After a successful sudo with the code | Further **sudo** calls skip the code for **5 minutes**. SSH login still needs the current code. |
| Logs | The code is never written to `ops.log` or tool results. |

Previous 3-minute window is accepted so a code that just rotated still works once.

## Safety notes

- Use this only against hosts you are authorized to manage.
- `linux_read_file` refuses `/etc/shadow`, sudoers, and private key material.
- Stored secret strings are redacted if they appear in command output.
- Logs go to **stderr** so they cannot corrupt the stdio MCP stream. The durable ops log is `%APPDATA%\linux-mcp-manager\ops.log` (no passwords, keys, or verification codes).
- Do not commit `%APPDATA%\linux-mcp-manager\` or any `.vault` / key files.
