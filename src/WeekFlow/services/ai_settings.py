"""Native settings dialog. No credentials pass through the Electron renderer."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QLabel, QLineEdit, QMessageBox, QVBoxLayout,
)

from WeekFlow.services.ai_config import (
    AIConfig, AIConfigError, load_ai_config, managed_by_environment, save_ai_config,
)


class AISettingsDialog(QDialog):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("WeekFlow · 设置 AI")
        self.setMinimumWidth(510)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(10)
        layout.addWidget(QLabel("接口地址（Base URL）"))
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://api.example.com/v1")
        layout.addWidget(self.url)
        layout.addWidget(QLabel("API Key"))
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("填写服务商密钥，本机免密接口可留空")
        layout.addWidget(self.key)
        layout.addWidget(QLabel("模型名称（Model）"))
        self.model = QLineEdit()
        self.model.setPlaceholderText("填写服务商提供的模型名称或接入点 ID")
        layout.addWidget(self.model)

        self.note = QLabel(
            "所有周报都用这个接口润色。支持 OpenAI 兼容的基础地址和完整的 "
            "/chat/completions 或 /responses 地址。设置保存在 Windows 凭据管理器中，"
            "更改地址后请重新输入密钥。"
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
        self.model.setText(current.model)
        self.url.textChanged.connect(self.key.clear)

    def _save(self) -> None:
        try:
            save_ai_config(AIConfig(self.url.text(), self.key.text(), self.model.text()))
        except AIConfigError as exc:
            QMessageBox.warning(self, "未保存", str(exc))
            return
        self.accept()

    def _clear(self) -> None:
        answer = QMessageBox.question(self, "清除设置", "清除本机 WeekFlow 的接口地址、API Key 和模型名称？周报内容会保留。")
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
        raise AIConfigError("AI 由环境变量管理。请修改 WEEKFLOW_AI_BASE_URL、WEEKFLOW_AI_API_KEY 和 WEEKFLOW_AI_MODEL 后重启。")
    # The standalone Electron bridge does not otherwise need a Qt event loop.
    if QApplication.instance() is None:
        QApplication([])
    dialog = AISettingsDialog()
    dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    dialog.exec()
    dialog.key.clear()
