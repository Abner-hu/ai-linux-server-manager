"""Qt6 credential window (PySide6). TOTP unlock; table is metadata only."""

from __future__ import annotations

import logging
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from linux_mcp_manager.audit import record_event
from linux_mcp_manager.credential_ops import public_summary, save_credential, table_rows
from linux_mcp_manager.totp import (
    InvalidTotp,
    begin_enroll,
    confirm_enroll,
    is_enrolled,
    qr_matrix,
    verify_totp,
)
from linux_mcp_manager.vault import Vault, VaultError

log = logging.getLogger("linux_mcp_manager.credential_gui")

TABLE_HEADERS = (
    "Name",
    "Host",
    "Port",
    "Username",
    "Auth",
    "Password",
    "Key",
    "Passphrase",
)


def _matrix_to_pixmap(matrix: list[list[bool]], min_pixels: int = 280) -> QPixmap:
    modules = len(matrix)
    scale = max(6, (min_pixels + modules - 1) // modules)
    size = modules * scale
    image = QImage(size, size, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    black = QColor("black")
    for y, row in enumerate(matrix):
        for x, cell in enumerate(row):
            if not cell:
                continue
            for dy in range(scale):
                for dx in range(scale):
                    image.setPixelColor(x * scale + dx, y * scale + dy, black)
    return QPixmap.fromImage(image)


class EnrollDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add TOTP — scan QR code")
        self.setModal(True)
        self.setMinimumWidth(420)
        pending = begin_enroll()
        self._secret = pending["secret"]
        layout = QVBoxLayout(self)
        caption = QLabel(
            "使用 Google Authenticator 扫描此二维码添加 TOTP。\n"
            "Scan this QR code with Google Authenticator to add TOTP, then enter the 6-digit code."
        )
        caption.setWordWrap(True)
        caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(caption)
        qr_label = QLabel()
        qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_label.setMinimumSize(280, 280)
        try:
            qr_label.setPixmap(_matrix_to_pixmap(qr_matrix(pending["uri"])))
        except Exception as exc:  # noqa: BLE001
            log.exception("TOTP QR generation failed")
            qr_label.setText(str(exc))
        layout.addWidget(qr_label)

        self._secret_edit = QLineEdit(self._secret)
        self._secret_edit.setReadOnly(True)
        self._secret_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._secret_edit.setVisible(False)
        show = QPushButton("Can't scan? Show setup key")
        show.setCheckable(True)
        show.toggled.connect(self._toggle_setup_key)
        layout.addWidget(show)
        layout.addWidget(self._secret_edit)

        self.code_edit = QLineEdit()
        self.code_edit.setMaxLength(6)
        self.code_edit.setPlaceholderText("6-digit code")
        form = QFormLayout()
        form.addRow("Authenticator code", self.code_edit)
        layout.addLayout(form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._confirm)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _toggle_setup_key(self, checked: bool) -> None:
        self._secret_edit.setVisible(checked)
        self._secret_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )

    def _confirm(self) -> None:
        try:
            confirm_enroll(self._secret, self.code_edit.text())
        except InvalidTotp as exc:
            QMessageBox.critical(self, "TOTP", str(exc))
            return
        self.accept()


class UnlockDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Unlock credentials")
        self.setModal(True)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Enter the current Google Authenticator code to open the credential window."))
        self.code_edit = QLineEdit()
        self.code_edit.setMaxLength(6)
        self.code_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.code_edit.setPlaceholderText("6-digit TOTP")
        form = QFormLayout()
        form.addRow("TOTP", self.code_edit)
        layout.addLayout(form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._unlock)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _unlock(self) -> None:
        if not verify_totp(self.code_edit.text()):
            record_event("gui", "unlock", ok=False)
            QMessageBox.critical(self, "TOTP", "TOTP is invalid or expired.")
            return
        record_event("gui", "unlock", ok=True)
        self.accept()


class AddPasswordDialog(QDialog):
    def __init__(self, vault: Vault, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.vault = vault
        self.setWindowTitle("Add Password")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name_edit = QLineEdit()
        self.host_edit = QLineEdit()
        self.port_edit = QLineEdit("22")
        self.username_edit = QLineEdit()
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Name", self.name_edit)
        form.addRow("Host", self.host_edit)
        form.addRow("Port", self.port_edit)
        form.addRow("Username", self.username_edit)
        form.addRow("Password", self.password_edit)
        layout.addLayout(form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _save(self) -> None:
        try:
            port = int((self.port_edit.text() or "22").strip())
            public = save_credential(
                name=self.name_edit.text(),
                host=self.host_edit.text(),
                username=self.username_edit.text(),
                port=port,
                password=self.password_edit.text() or None,
                vault=self.vault,
            )
        except ValueError:
            QMessageBox.critical(self, "Credentials", "Port must be an integer.")
            return
        except VaultError as exc:
            record_event("gui", "save", ok=False, error=str(exc), name=self.name_edit.text().strip())
            QMessageBox.critical(self, "Credentials", str(exc))
            return
        self.password_edit.clear()
        record_event("gui", "save", ok=True, **public)
        QMessageBox.information(self, "Credentials", public_summary(public))
        self.accept()


class AddKeyDialog(QDialog):
    def __init__(self, vault: Vault, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.vault = vault
        self.setWindowTitle("Add Key")
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name_edit = QLineEdit()
        self.host_edit = QLineEdit()
        self.port_edit = QLineEdit("22")
        self.username_edit = QLineEdit()
        self.key_path_edit = QLineEdit()
        self.passphrase_edit = QLineEdit()
        self.passphrase_edit.setEchoMode(QLineEdit.EchoMode.Password)
        key_row = QWidget()
        key_row_layout = QHBoxLayout(key_row)
        key_row_layout.setContentsMargins(0, 0, 0, 0)
        key_row_layout.addWidget(self.key_path_edit, 1)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        key_row_layout.addWidget(browse)
        form.addRow("Name", self.name_edit)
        form.addRow("Host", self.host_edit)
        form.addRow("Port", self.port_edit)
        form.addRow("Username", self.username_edit)
        form.addRow("Key path", key_row)
        form.addRow("Key passphrase", self.passphrase_edit)
        layout.addLayout(form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _browse(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(self, "Select private key file")
        if path:
            self.key_path_edit.setText(path)

    def _save(self) -> None:
        try:
            port = int((self.port_edit.text() or "22").strip())
            public = save_credential(
                name=self.name_edit.text(),
                host=self.host_edit.text(),
                username=self.username_edit.text(),
                port=port,
                key_path=self.key_path_edit.text() or None,
                passphrase=self.passphrase_edit.text() or None,
                vault=self.vault,
            )
        except ValueError:
            QMessageBox.critical(self, "Credentials", "Port must be an integer.")
            return
        except VaultError as exc:
            record_event("gui", "save", ok=False, error=str(exc), name=self.name_edit.text().strip())
            QMessageBox.critical(self, "Credentials", str(exc))
            return
        self.passphrase_edit.clear()
        record_event("gui", "save", ok=True, **public)
        QMessageBox.information(self, "Credentials", public_summary(public))
        self.accept()


class CredentialWindow(QMainWindow):
    def __init__(self, vault: Vault | None = None) -> None:
        super().__init__()
        self.vault = vault or Vault()
        self.setWindowTitle("Linux MCP Manager — Credentials")
        self.resize(860, 480)
        self._build()
        self._refresh_table()

    def _build(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)

        buttons = QHBoxLayout()
        add_password = QPushButton("Add Password")
        add_password.clicked.connect(self._add_password)
        add_key = QPushButton("Add Key")
        add_key.clicked.connect(self._add_key)
        buttons.addWidget(add_password)
        buttons.addWidget(add_key)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        self.table = QTableWidget(0, len(TABLE_HEADERS))
        self.table.setHorizontalHeaderLabels(list(TABLE_HEADERS))
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 1)

        self.status = QLabel("")
        layout.addWidget(self.status)
        path_label = QLabel(f"Encrypted vault: {self.vault.path}")
        path_label.setStyleSheet("color: #555;")
        layout.addWidget(path_label)

    def _refresh_table(self) -> None:
        try:
            rows = table_rows(self.vault)
        except VaultError as exc:
            self.status.setText(str(exc))
            return
        self.table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            values = (
                str(row.get("name") or ""),
                str(row.get("host") or ""),
                str(row.get("port") or ""),
                str(row.get("username") or ""),
                str(row.get("auth_type") or ""),
                "yes" if row.get("has_password") else "no",
                "yes" if row.get("has_private_key") else "no",
                "yes" if row.get("has_passphrase") else "no",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(index, column, item)
        self.status.setText(f"{len(rows)} credential(s) in vault")
        record_event("gui", "list", names=[row.get("name") for row in rows], count=len(rows))

    def _add_password(self) -> None:
        dialog = AddPasswordDialog(self.vault, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._refresh_table()

    def _add_key(self) -> None:
        dialog = AddKeyDialog(self.vault, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._refresh_table()


def _gate_window() -> bool:
    if not is_enrolled():
        return EnrollDialog().exec() == QDialog.DialogCode.Accepted
    return UnlockDialog().exec() == QDialog.DialogCode.Accepted


def run() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s", stream=sys.stderr)
    app = QApplication.instance() or QApplication(sys.argv)
    if not _gate_window():
        raise SystemExit(0)
    window = CredentialWindow()
    window.show()
    raise SystemExit(app.exec())


def main() -> None:
    run()


if __name__ == "__main__":
    main()
