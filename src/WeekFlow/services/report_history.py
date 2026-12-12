"""Atomic, per-report drafts and local restore points."""
from __future__ import annotations

import json
import ntpath
import os
import re
import time
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from WeekFlow.models.report import WeeklyReport


MAX_SNAPSHOTS = 30
_VERSION = re.compile(r"[0-9]{20}")


class ReportHistory:
    def __init__(self, root: Path, stem: str) -> None:
        if not isinstance(stem, str) or not stem or stem in {".", ".."}:
            raise ValueError("周报文件名无效。")
        if ntpath.basename(stem) != stem or ntpath.isreserved(stem):
            raise ValueError("周报文件名无效。")
        self._stem = stem
        self._folder = Path(root).resolve() / "data" / stem / ".history"

    def _checked_folder(self) -> Path:
        if self._folder.resolve() != self._folder:
            raise ValueError("周报历史目录不能指向其他位置。")
        return self._folder

    def _write(self, entry_id: str, payload: dict, label: str) -> None:
        directory = self._checked_folder()
        directory.mkdir(parents=True, exist_ok=True)
        record = {
            "stem": self._stem,
            "time": datetime.now().isoformat(sep=" ", timespec="seconds"),
            "label": label,
            "report": payload,
        }
        stream = NamedTemporaryFile("w", dir=directory, encoding="utf-8", delete=False)
        temporary = Path(stream.name)
        try:
            with stream:
                json.dump(record, stream, ensure_ascii=False)
                stream.flush()
                os.fsync(stream.fileno())
            temporary.replace(directory / f"{entry_id}.json")
        finally:
            temporary.unlink(missing_ok=True)

    def _read(self, entry_id: str) -> dict | None:
        path = self._checked_folder() / f"{entry_id}.json"
        try:
            if path.is_symlink() or not path.is_file():
                return None
            data = json.loads(path.read_bytes())
            if data["stem"] != self._stem or not isinstance(data["label"], str):
                return None
            datetime.fromisoformat(data["time"])
            payload = data["report"]
            # A damaged record must not turn into a blank report via model defaults.
            if WeeklyReport.from_dict(payload).to_dict() != payload:
                return None
            return data
        except (KeyError, TypeError, ValueError, AttributeError, RecursionError, OSError):
            return None

    def write_draft(self, report: WeeklyReport) -> None:
        self._write("draft", report.to_dict(), "自动保存")

    def read_draft(self) -> WeeklyReport | None:
        entry = self._read("draft")
        return WeeklyReport.from_dict(entry["report"]) if entry else None

    def clear_draft(self) -> None:
        (self._checked_folder() / "draft.json").unlink(missing_ok=True)

    def _versions(self) -> list[Path]:
        paths = self._checked_folder().glob("*.json")
        return sorted(
            (p for p in paths if _VERSION.fullmatch(p.stem) and not p.is_symlink() and p.is_file()),
            reverse=True,
        )

    def snapshot(self, report: WeeklyReport, reason: str) -> None:
        versions = self._versions()
        payload = report.to_dict()
        previous = self._read(versions[0].stem) if versions else None
        if previous and previous["report"] == payload:
            # A later save of the same text should not erase why it was backed up.
            keep_reason = previous["label"] in {"AI 润色前", "恢复前"} and reason in {"上次保存", "手动保存", "自动保存"}
            if previous["label"] != reason and not keep_reason:
                self._write(versions[0].stem, payload, reason)
            return

        # Keep creation order even when the wall clock is adjusted backwards.
        serial = max(time.time_ns(), int(versions[0].stem) + 1 if versions else 0)
        self._write(f"{serial:020d}", payload, reason)
        for old in versions[MAX_SNAPSHOTS - 1:]:
            old.unlink(missing_ok=True)

    def entries(self) -> list[dict[str, str]]:
        entries = []
        for path in self._versions():
            record = self._read(path.stem)
            if record is not None:
                entries.append({"id": path.stem, "label": record["label"], "time": record["time"]})
        return entries

    def load(self, entry_id: str) -> WeeklyReport:
        if not isinstance(entry_id, str) or not _VERSION.fullmatch(entry_id):
            raise ValueError("无效的历史版本编号。")
        record = self._read(entry_id)
        if record is None:
            raise ValueError("找不到该历史版本，或该版本已损坏。请刷新后重试。")
        return WeeklyReport.from_dict(record["report"])
