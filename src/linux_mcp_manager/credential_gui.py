"""Windows dialog to add/update named vault credentials. Secrets are not logged."""

from __future__ import annotations

import logging
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any

from linux_mcp_manager.vault import Vault, VaultError

log = logging.getLogger("linux_mcp_manager.credential_gui")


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
        log.info("Updated credential %s via GUI", name)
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
    log.info("Added credential %s via GUI", name)
    return public


def public_summary(public: dict[str, Any]) -> str:
    auth = public.get("auth_type") or "unknown"
    return (
        f"Saved {public.get('name')!r} → {public.get('username')}@{public.get('host')}:"
        f"{public.get('port')} ({auth})"
    )


class CredentialApp(ttk.Frame):
    def __init__(self, master: tk.Tk, vault: Vault | None = None) -> None:
        super().__init__(master, padding=12)
        self.vault = vault or Vault()
        self.pack(fill=tk.BOTH, expand=True)
        master.title("Linux MCP Manager — Credentials")
        master.minsize(520, 420)
        master.resizable(True, True)
        self._build()
        self._refresh_list()

    def _build(self) -> None:
        outer = ttk.Panedwindow(self, orient=tk.HORIZONTAL)
        outer.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(outer, padding=(0, 0, 8, 0))
        right = ttk.Frame(outer)
        outer.add(left, weight=1)
        outer.add(right, weight=2)

        ttk.Label(left, text="Saved names").pack(anchor=tk.W)
        self.listbox = tk.Listbox(left, height=16, exportselection=False)
        self.listbox.pack(fill=tk.BOTH, expand=True)
        self.listbox.bind("<<ListboxSelect>>", self._on_select)
        ttk.Button(left, text="Refresh", command=self._refresh_list).pack(fill=tk.X, pady=(6, 0))

        form = ttk.Frame(right)
        form.pack(fill=tk.BOTH, expand=True)
        self.vars = {
            "name": tk.StringVar(),
            "host": tk.StringVar(),
            "port": tk.StringVar(value="22"),
            "username": tk.StringVar(),
            "password": tk.StringVar(),
            "key_path": tk.StringVar(),
            "passphrase": tk.StringVar(),
        }
        rows = (
            ("Name", "name", False),
            ("Host", "host", False),
            ("Port", "port", False),
            ("Username", "username", False),
            ("Password", "password", True),
            ("Key path", "key_path", False),
            ("Key passphrase", "passphrase", True),
        )
        for row, (label, key, secret) in enumerate(rows):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky=tk.W, pady=3)
            show = "*" if secret else ""
            entry = ttk.Entry(form, textvariable=self.vars[key], show=show, width=36)
            entry.grid(row=row, column=1, sticky=tk.EW, pady=3, padx=(8, 0))
            if key == "key_path":
                ttk.Button(form, text="Browse…", command=self._browse_key).grid(
                    row=row, column=2, padx=(6, 0)
                )
        form.columnconfigure(1, weight=1)

        hint = ttk.Label(
            right,
            text="Password and key fields are hidden. Empty secrets on an existing name leave the stored secret unchanged.",
            wraplength=360,
        )
        hint.pack(fill=tk.X, pady=(8, 4))

        buttons = ttk.Frame(right)
        buttons.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(buttons, text="Save", command=self._save).pack(side=tk.LEFT)
        ttk.Button(buttons, text="Clear form", command=self._clear).pack(side=tk.LEFT, padx=6)

        self.status = ttk.Label(self, text="")
        self.status.pack(fill=tk.X, pady=(10, 0))

        vault_path = str(self.vault.path)
        ttk.Label(self, text=f"Vault: {vault_path}", foreground="#555").pack(anchor=tk.W, pady=(4, 0))

    def _browse_key(self) -> None:
        path = filedialog.askopenfilename(title="Select private key file")
        if path:
            self.vars["key_path"].set(path)

    def _refresh_list(self) -> None:
        try:
            items = self.vault.list_credentials()
        except VaultError as exc:
            self.status.configure(text=str(exc))
            return
        self.listbox.delete(0, tk.END)
        for item in items:
            self.listbox.insert(tk.END, item["name"])
        self.status.configure(text=f"{len(items)} credential(s) in vault")

    def _on_select(self, _event: object = None) -> None:
        selection = self.listbox.curselection()
        if not selection:
            return
        name = self.listbox.get(selection[0])
        try:
            public = self.vault.get_public(name)
        except VaultError as exc:
            self.status.configure(text=str(exc))
            return
        self.vars["name"].set(str(public.get("name") or ""))
        self.vars["host"].set(str(public.get("host") or ""))
        self.vars["port"].set(str(public.get("port") or 22))
        self.vars["username"].set(str(public.get("username") or ""))
        self.vars["password"].set("")
        self.vars["key_path"].set("")
        self.vars["passphrase"].set("")
        self.status.configure(text=f"Loaded {name!r} (secrets not shown)")

    def _clear(self) -> None:
        for key, var in self.vars.items():
            var.set("22" if key == "port" else "")
        self.listbox.selection_clear(0, tk.END)
        self.status.configure(text="Form cleared")

    def _save(self) -> None:
        try:
            port = int((self.vars["port"].get() or "22").strip())
        except ValueError:
            messagebox.showerror("Credentials", "Port must be an integer.")
            return
        try:
            public = save_credential(
                name=self.vars["name"].get(),
                host=self.vars["host"].get(),
                username=self.vars["username"].get(),
                port=port,
                password=self.vars["password"].get() or None,
                key_path=self.vars["key_path"].get() or None,
                passphrase=self.vars["passphrase"].get() or None,
                vault=self.vault,
            )
        except VaultError as exc:
            messagebox.showerror("Credentials", str(exc))
            self.status.configure(text=str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            log.exception("GUI save failed")
            messagebox.showerror("Credentials", f"{type(exc).__name__}")
            return
        self.vars["password"].set("")
        self.vars["passphrase"].set("")
        summary = public_summary(public)
        self.status.configure(text=summary)
        messagebox.showinfo("Credentials", summary)
        self._refresh_list()


def run() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s", stream=sys.stderr)
    root = tk.Tk()
    try:
        root.call("tk", "scaling", 1.2)
    except tk.TclError:
        pass
    CredentialApp(root)
    root.mainloop()


def main() -> None:
    run()


if __name__ == "__main__":
    main()
