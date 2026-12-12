# Linux MCP Manager

Stdio **MCP server** for Linux hosts you already administer. AI clients such as **Cursor** and **Codex** launch it locally. SSH passwords, keys, and passphrases live in **this product’s encrypted vault**, not in chat and not in MCP client config.

## What you get

- Named credentials: **add / list / update / delete** (Qt6 table; Add Password / Add Key)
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
| TOTP secret | Windows Credential Manager (`linux-mcp-manager` / `totp-secret`), else `%APPDATA%\linux-mcp-manager\totp.secret` |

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

**First launch (add TOTP):** the window shows a **QR code**. Open **Google Authenticator → Scan a QR code** and scan it, then type the 6-digit code to finish enrollment. **Later launches:** type the current TOTP to unlock. There is no on-screen rotating code.

After unlock you see a **table of stored credentials** (name, host, port, username, auth type, and whether a password/key/passphrase is stored). Secret values are never shown in the table. Buttons above the table: **Add Password** and **Add Key**. Password and key fields are masked. That writes the same encrypted vault the MCP server uses (`%APPDATA%\linux-mcp-manager\`).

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
3. Enroll TOTP in the credential window (Google Authenticator) if you have not already.
4. `ssh_test` with `credential_name` and `totp` (current Google Authenticator code). If the tool returns `needs_totp`, ask the user for the code and retry.
5. `linux_disk`, `linux_memory`, `linux_processes`, `linux_services`, `ssh_run`, or `linux_read_file` — same `totp`.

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
      "args": [],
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

Two onefile binaries (built separately). Windows file icons come from `icon\`:

| Exe | Role | Icon |
| --- | --- | --- |
| `dist\linux-mcp-manager.exe` | Stdio MCP server for Cursor/Codex (console) | `icon\mcp.png` |
| `dist\linux-mcp-credentials.exe` | Qt6 (PySide6) credential window (no console). TOTP enroll/unlock, then Add Password / Add Key. Same vault. | `icon\secure.png` |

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
| `ssh_test` | Connect; requires `totp` from Google Authenticator |
| `ssh_run` | Run a command; requires `totp` |
| `linux_processes` | `ps aux` (requires `totp`) |
| `linux_services` | `systemctl` or `service --status-all` (requires `totp`) |
| `linux_disk` | `df -hT` (requires `totp`) |
| `linux_memory` | `free -h` / `/proc/meminfo` (requires `totp`) |
| `linux_read_file` | Small absolute paths; blocks private keys and shadow files (requires `totp`) |

## TOTP (Google Authenticator)

There is **no** on-screen rotating code. Enrollment and later unlock use **Google Authenticator** (RFC 6238, SHA-1, 30-second, 6-digit).

| Rule | Behavior |
| --- | --- |
| Add TOTP (first GUI launch) | Show a large QR (`otpauth://totp/...`). Scan it in Google Authenticator, then type one TOTP to confirm. The secret is stored in Windows Credential Manager (`totp-secret`) or `%APPDATA%\linux-mcp-manager\totp.secret`. |
| Later GUI launches | Type the current TOTP to unlock the credential table. |
| MCP tools that use a stored credential | The AI must pass the current code as `totp`. Missing code or not enrolled → `{ok: false, needs_totp: true, reason: "missing" or "not_enrolled", prompt: ...}`. Wrong/expired code → tool error. |
| Adjacent window | The previous and next 30-second step are accepted. |
| Logs | TOTP codes, the TOTP secret, and the otpauth URI are never written to `ops.log` or tool results. Never put `LINUX_MCP_TOTP_SECRET` in MCP client config. |

## Safety notes

- Use this only against hosts you are authorized to manage.
- `linux_read_file` refuses `/etc/shadow`, sudoers, and private key material.
- Stored secret strings are redacted if they appear in command output.
- Logs go to **stderr** so they cannot corrupt the stdio MCP stream. The durable ops log is `%APPDATA%\linux-mcp-manager\ops.log` (no passwords, keys, or TOTP codes).
- Do not commit `%APPDATA%\linux-mcp-manager\` or any `.vault` / key files.
