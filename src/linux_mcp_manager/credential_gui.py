"""Qt6 credential window (PySide6). Secrets are never logged or shown after save."""

from __future__ import annotations

import logging
import sys
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from linux_mcp_manager.audit import record_event
from linux_mcp_manager.credential_ops import public_summary, save_credential
from linux_mcp_manager.otp import display_state
from linux_mcp_manager.vault import Vault, VaultError

log = logging.getLogger("linux_mcp_manager.credential_gui")


class CredentialWindow(QMainWindow):
    def __init__(self, vault: Vault | None = None) -> None:
        super().__init__()
        self.vault = vault or Vault()
        self.setWindowTitle("Linux MCP Manager — Credentials")
        self.resize(720, 560)
        self._build()
        self._refresh_list()
        self._otp_timer = QTimer(self)
        self._otp_timer.timeout.connect(self._refresh_otp)
        self._otp_timer.start(1000)
        self._refresh_otp()

    def _build(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)

        otp_box = QWidget()
        otp_layout = QVBoxLayout(otp_box)
        otp_layout.setContentsMargins(0, 0, 0, 8)
        otp_caption = QLabel("Verification code (give this to the AI for SSH / sudo)")
        self.otp_code_label = QLabel("------")
        otp_font = QFont("Consolas")
        otp_font.setPointSize(28)
        otp_font.setBold(True)
        self.otp_code_label.setFont(otp_font)
        self.otp_code_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.otp_remain_label = QLabel("Refreshes every 3 minutes")
        self.otp_remain_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        otp_layout.addWidget(otp_caption)
        otp_layout.addWidget(self.otp_code_label)
        otp_layout.addWidget(self.otp_remain_label)
        layout.addWidget(otp_box)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(splitter, 1)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.addWidget(QLabel("Saved names"))
        self.list_widget = QListWidget()
        self.list_widget.currentTextChanged.connect(self._on_select)
        left_layout.addWidget(self.list_widget, 1)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self._refresh_list)
        left_layout.addWidget(refresh)
        splitter.addWidget(left)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        form = QFormLayout()
        self.name_edit = QLineEdit()
        self.host_edit = QLineEdit()
        self.port_edit = QLineEdit("22")
        self.username_edit = QLineEdit()
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_path_edit = QLineEdit()
        self.passphrase_edit = QLineEdit()
        self.passphrase_edit.setEchoMode(QLineEdit.EchoMode.Password)

        key_row = QWidget()
        key_row_layout = QHBoxLayout(key_row)
        key_row_layout.setContentsMargins(0, 0, 0, 0)
        key_row_layout.addWidget(self.key_path_edit, 1)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse_key)
        key_row_layout.addWidget(browse)

        form.addRow("Name", self.name_edit)
        form.addRow("Host", self.host_edit)
        form.addRow("Port", self.port_edit)
        form.addRow("Username", self.username_edit)
        form.addRow("Password", self.password_edit)
        form.addRow("Key path", key_row)
        form.addRow("Key passphrase", self.passphrase_edit)
        right_layout.addLayout(form)

        hint = QLabel(
            "Password fields are masked. Empty secrets on an existing name leave the stored secret unchanged."
        )
        hint.setWordWrap(True)
        right_layout.addWidget(hint)

        buttons = QHBoxLayout()
        save = QPushButton("Save")
        save.clicked.connect(self._save)
        clear = QPushButton("Clear form")
        clear.clicked.connect(self._clear)
        buttons.addWidget(save)
        buttons.addWidget(clear)
        buttons.addStretch(1)
        right_layout.addLayout(buttons)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)

        self.status = QLabel("")
        layout.addWidget(self.status)
        path_label = QLabel(f"Encrypted vault: {self.vault.path}")
        path_label.setStyleSheet("color: #555;")
        layout.addWidget(path_label)

    def _refresh_otp(self) -> None:
        state = display_state()
        self.otp_code_label.setText(state["code"])
        remain = int(state["seconds_remaining"])
        self.otp_remain_label.setText(f"Refreshes in {remain}s (every 3 minutes)")

    def _browse_key(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(self, "Select private key file")
        if path:
            self.key_path_edit.setText(path)

    def _refresh_list(self) -> None:
        try:
            items = self.vault.list_credentials()
        except VaultError as exc:
            self.status.setText(str(exc))
            return
        self.list_widget.blockSignals(True)
        self.list_widget.clear()
        for item in items:
            self.list_widget.addItem(item["name"])
        self.list_widget.blockSignals(False)
        self.status.setText(f"{len(items)} credential(s) in vault")
        record_event("gui", "list", names=[item["name"] for item in items], count=len(items))

    def _on_select(self, name: str) -> None:
        if not name:
            return
        try:
            public = self.vault.get_public(name)
        except VaultError as exc:
            self.status.setText(str(exc))
            return
        self.name_edit.setText(str(public.get("name") or ""))
        self.host_edit.setText(str(public.get("host") or ""))
        self.port_edit.setText(str(public.get("port") or 22))
        self.username_edit.setText(str(public.get("username") or ""))
        self.password_edit.clear()
        self.key_path_edit.clear()
        self.passphrase_edit.clear()
        self.status.setText(f"Loaded {name!r} (secrets not shown)")
        record_event(
            "gui",
            "load",
            name=public.get("name"),
            host=public.get("host"),
            username=public.get("username"),
            port=public.get("port"),
            auth_type=public.get("auth_type"),
        )

    def _clear(self) -> None:
        self.name_edit.clear()
        self.host_edit.clear()
        self.port_edit.setText("22")
        self.username_edit.clear()
        self.password_edit.clear()
        self.key_path_edit.clear()
        self.passphrase_edit.clear()
        self.list_widget.clearSelection()
        self.status.setText("Form cleared")

    def _save(self) -> None:
        try:
            port = int((self.port_edit.text() or "22").strip())
        except ValueError:
            QMessageBox.critical(self, "Credentials", "Port must be an integer.")
            return
        try:
            public = save_credential(
                name=self.name_edit.text(),
                host=self.host_edit.text(),
                username=self.username_edit.text(),
                port=port,
                password=self.password_edit.text() or None,
                key_path=self.key_path_edit.text() or None,
                passphrase=self.passphrase_edit.text() or None,
                vault=self.vault,
            )
        except VaultError as exc:
            record_event("gui", "save", ok=False, error=str(exc), name=self.name_edit.text().strip())
            QMessageBox.critical(self, "Credentials", str(exc))
            self.status.setText(str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            log.exception("GUI save failed")
            record_event("gui", "save", ok=False, error=type(exc).__name__)
            QMessageBox.critical(self, "Credentials", type(exc).__name__)
            return
        self.password_edit.clear()
        self.passphrase_edit.clear()
        summary = public_summary(public)
        record_event("gui", "save", ok=True, **public)
        self.status.setText(summary)
        QMessageBox.information(self, "Credentials", summary)
        self._refresh_list()


def run() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s", stream=sys.stderr)
    app = QApplication.instance() or QApplication(sys.argv)
    window = CredentialWindow()
    window.show()
    raise SystemExit(app.exec())


def main() -> None:
    run()


if __name__ == "__main__":
    main()
