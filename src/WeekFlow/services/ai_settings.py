"""Native settings dialog. No credentials pass through the Electron renderer."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPlainTextEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget,
)

from WeekFlow.services.ai_config import (
    AIConfig, AIConfigError, load_ai_config, managed_by_environment, save_ai_config,
)
from WeekFlow.services.polish_style import LEVELS, STYLES, PolishStyle, load_style


class AISettingsDialog(QDialog):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("WeekFlow · 设置 AI")
        self.setMinimumWidth(540)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(14)
        tabs = QTabWidget()
        outer.addWidget(tabs)
        connection = QWidget()
        tabs.addTab(connection, "接口设置")
        layout = QVBoxLayout(connection)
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
        layout.addStretch()
        self.managed = managed_by_environment()
        self.has_connection = False
        if self.managed:
            self.note.setText("接口由环境变量管理。可以在“润色偏好”页调整风格和提示词。")
            for field in (self.url, self.key, self.model):
                field.setEnabled(False)

        preferences = QWidget()
        tabs.addTab(preferences, "润色偏好")
        prefs = QVBoxLayout(preferences)
        prefs.setContentsMargins(20, 18, 20, 18)
        prefs.setSpacing(10)
        self.style_choice = QComboBox()
        self.style_choice.addItems(list(STYLES))
        self.level = QComboBox()
        self.level.addItems(list(LEVELS))
        row = QHBoxLayout()
        for title, field in [("风格", self.style_choice), ("润色程度", self.level)]:
            row.addWidget(QLabel(title))
            row.addWidget(field, 1)
        prefs.addLayout(row)
        prefs.addWidget(QLabel("全局提示词（可选，最多 2000 字）"))
        self.instruction = QPlainTextEdit()
        self.instruction.setPlaceholderText("例如：保留我的第一人称表达，少用套话，尽量保持原文长度。")
        prefs.addWidget(self.instruction, 1)
        hint = QLabel("所有周报共用。提示词会随润色请求发给你设置的接口，请勿填写密钥或私人信息。")
        hint.setWordWrap(True)
        prefs.addWidget(hint)
        reset = QPushButton("恢复默认偏好")
        reset.clicked.connect(lambda: self._set_style(PolishStyle()))
        prefs.addWidget(reset, 0, Qt.AlignmentFlag.AlignLeft)
        self._set_style(load_style())
        buttons = QDialogButtonBox()
        self.clear_button = buttons.addButton("清除接口", QDialogButtonBox.ButtonRole.DestructiveRole)
        self.clear_button.setVisible(not self.managed)
        self.clear_button.clicked.connect(self._clear)
        buttons.addButton("取消", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.addButton("保存", QDialogButtonBox.ButtonRole.AcceptRole).setDefault(True)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        if self.managed:
            return
        try:
            current = load_ai_config()
        except AIConfigError:
            return
        self.url.setText(current.base_url)
        self.key.setText(current.api_key)
        self.model.setText(current.model)
        self.has_connection = True
        self.url.textChanged.connect(self.key.clear)

    def _set_style(self, style: PolishStyle) -> None:
        self.style_choice.setCurrentText(style.style)
        self.level.setCurrentText(style.level)
        self.instruction.setPlainText(style.instruction)

    def _save(self) -> None:
        try:
            prefs = PolishStyle(self.style_choice.currentText(), self.level.currentText(),
                                self.instruction.toPlainText().strip())
            if not self.managed and (self.has_connection or self.url.text() or self.key.text() or self.model.text()):
                save_ai_config(AIConfig(self.url.text(), self.key.text(), self.model.text()))
            prefs.save()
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
    # The standalone Electron bridge does not otherwise need a Qt event loop.
    if QApplication.instance() is None:
        QApplication([])
    dialog = AISettingsDialog()
    dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    dialog.exec()
    dialog.key.clear()
