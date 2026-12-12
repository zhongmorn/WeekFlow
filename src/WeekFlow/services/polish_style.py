"""Per-user writing preferences. Kept outside project data and credentials."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from WeekFlow.services.ai_config import AIConfigError, DEFAULT_SYSTEM_PROMPT

STYLES = {
    "自然简洁": "",
    "正式商务": "用正式、清楚的商务表达，避免空话和夸张。",
    "学术科研": "采用客观严谨的学术表达，准确区分观察、推测和结论。",
    "技术汇报": "突出具体动作、问题和结果，保持术语、参数与版本号不变。",
    "保留个人表达": "保留原文的口吻、情绪与常用表达。",
}
LEVELS = {
    "轻度": "只修正错字、标点和明显的语病。",
    "适中": "",
    "深入": "可调整句式，删去赘词，保留原有分段、论点与细节。",
}


def _preferences_path() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".config")
    return base / "WeekFlow" / "polish.json"


@dataclass(frozen=True)
class PolishStyle:
    style: str = "自然简洁"
    level: str = "适中"
    instruction: str = ""

    def __post_init__(self) -> None:
        if self.style not in STYLES or self.level not in LEVELS:
            raise AIConfigError("请选择润色风格和程度。")
        if not isinstance(self.instruction, str) or len(self.instruction) > 2000:
            raise AIConfigError("自定义提示词最多 2000 字。")

    def prompt(self) -> str:
        return "\n".join(filter(None, [
            DEFAULT_SYSTEM_PROMPT, STYLES[self.style], LEVELS[self.level], self.instruction.strip(),
        ]))

    def save(self) -> None:
        path = _preferences_path()
        try:
            if self == PolishStyle():
                path.unlink(missing_ok=True)
                return
            path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
                temp = Path(stream.name)
            try:
                temp.write_text(json.dumps(asdict(self), ensure_ascii=False), encoding="utf-8")
                temp.replace(path)
            finally:
                temp.unlink(missing_ok=True)
        except OSError:
            raise AIConfigError("无法保存本机润色偏好，请检查文件夹权限。") from None


def load_style() -> PolishStyle:
    try:
        return PolishStyle(**json.loads(_preferences_path().read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError, RecursionError, AIConfigError):
        return PolishStyle()
