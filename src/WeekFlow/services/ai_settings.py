"""Native settings dialog. No credentials pass through the Electron renderer."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QLabel, QLineEdit, QMessageBox, QVBoxLayout,
)

from WeekFlow.services.ai_config import (
    AIConfig, AIConfigError, load_ai_config, managed_by_environment, save_ai_config,
)


class GatewayDialog(QDialog):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("WeekFlow · 设置 AI")
        self.setMinimumWidth(510)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(10)
        layout.addWidget(QLabel("共享网关地址"))
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://gateway.example.com/openai_passthrough/v1")
        layout.addWidget(self.url)
        layout.addWidget(QLabel("WeekFlow 专用虚拟密钥"))
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("请向管理员获取，勿填模型厂商密钥或管理密钥")
        layout.addWidget(self.key)

        self.note = QLabel(
            "模型由网关分配。设置保存在当前用户的 Windows 凭据管理器中，"
            "所有周报共用。更改地址时请重新输入密钥。"
        )
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setMinimumHeight(self.fontMetrics().height() * 3)
        layout.addWidget(self.note)
        buttons = QDialogButtonBox()
        self.clear_button = buttons.addButton("清除设置", QDialogButtonBox.ButtonRole.DestructiveRole)
        self.clear_button.clicked.connect(self._clear)
        buttons.addButton("取消", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.addButton("保存", QDialogButtonBox.ButtonRole.AcceptRole).setDefault(True)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        try:
            current = load_ai_config()
        except AIConfigError:
            return
        self.url.setText(current.base_url)
        self.key.setText(current.api_key)
        self.url.textChanged.connect(self.key.clear)

    def _save(self) -> None:
        try:
            save_ai_config(AIConfig(self.url.text(), self.key.text()))
        except AIConfigError as exc:
            QMessageBox.warning(self, "未保存", str(exc))
            return
        self.accept()

    def _clear(self) -> None:
        answer = QMessageBox.question(self, "清除设置", "清除本机 WeekFlow 的网关地址和虚拟密钥？周报内容会保留。")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            save_ai_config(None)
        except AIConfigError as exc:
            QMessageBox.warning(self, "未清除", str(exc))
            return
        self.accept()


def configure_ai() -> None:
    if managed_by_environment():
        raise AIConfigError("AI 由环境变量管理。请修改 WEEKFLOW_GATEWAY_URL 和 WEEKFLOW_GATEWAY_KEY 后重启。")
    # The standalone Electron bridge does not otherwise need a Qt event loop.
    if QApplication.instance() is None:
        QApplication([])
    dialog = GatewayDialog()
    dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    dialog.exec()
    dialog.key.clear()
