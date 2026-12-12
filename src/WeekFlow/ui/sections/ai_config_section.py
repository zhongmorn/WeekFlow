from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from WeekFlow.services.ai_config import AIConfigError, ai_status
from WeekFlow.services.ai_settings import configure_ai


class AIConfigSection(QWidget):
    test_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.status_label = QLabel()
        self.status_label.setTextFormat(Qt.PlainText)
        self.status_label.setWordWrap(True)

        self.configure_button = QPushButton("设置 AI")
        self.configure_button.clicked.connect(self._configure)
        self.test_button = QPushButton("测试连接")
        self.test_button.clicked.connect(self.test_requested.emit)

        helper = QLabel(
            "填写 OpenAI 兼容接口地址、API Key 和模型名。密钥不会写入周报。\n"
            "测试连接不会发送周报。润色时只发送所选范围的文字，在预览页可以润色全文。"
        )
        helper.setProperty("role", "muted")
        helper.setWordWrap(True)

        actions = QHBoxLayout()
        actions.addWidget(self.configure_button)
        actions.addWidget(self.test_button)
        actions.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(helper)
        layout.addLayout(actions)
        layout.addWidget(self.status_label)
        layout.addStretch()
        self._refresh_status()

    def _configure(self) -> None:
        try:
            configure_ai()
        except AIConfigError as exc:
            self.set_status_message(str(exc))
            return
        self._refresh_status()

    def _refresh_status(self) -> None:
        status = ai_status()
        self.set_status_message(status["message"])
        self.test_button.setEnabled(status["configured"])

    def set_status_message(self, message: str) -> None:
        self.status_label.setText(message)
