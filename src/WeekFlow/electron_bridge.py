from __future__ import annotations

import base64
import json
import ntpath
import re
import sys
import zipfile
from copy import copy, deepcopy
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import monotonic
from typing import Any
from urllib.parse import unquote
from uuid import uuid4

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage, QImageReader, QPainter

from WeekFlow.controllers.editor_controller import EditorController
from WeekFlow.models.report import WeeklyReport
from WeekFlow.services.ai import AIConfigError, AIService
from WeekFlow.services.ai_config import ai_status
from WeekFlow.services.ai_settings import configure_ai
from WeekFlow.services.polish_review import PolishReview
from WeekFlow.services.preview import build_preview_document
from WeekFlow.services.renderer import render_markdown, render_title
from WeekFlow.services.report_history import ReportHistory
from WeekFlow.services.rollover import build_next_report, copy_report_images, week_defaults
from WeekFlow.services.versioning import base_pair_paths, next_version_stem


class ElectronBridgeSession:
    def __init__(
        self,
        default_directory: Path | str | None = None,
        ai_service: AIService | None = None,
    ) -> None:
        self.default_directory = Path(default_directory or Path.cwd())
        self._ensure_data_tree()
        self.controller = EditorController(default_directory=self.default_directory)
        self.ai_service = ai_service or AIService()
        self._ai_status = ai_status()
        self._review: PolishReview | None = None
        self._has_draft = False
        self._saved_path: Path | None = None
        self._last_snapshot = monotonic()

    def handle(self, message: dict[str, Any]) -> dict[str, Any]:
        command = ""
        try:
            command = str(message.get("type", ""))
            payload = message.get("payload", {})
            if not isinstance(payload, dict):
                raise ValueError("Bridge payload must be an object")
            return {"ok": True, "state": self._dispatch(command, payload)}
        except Exception as exc:
            if command in {"configureAi", "testAi", "suggestPolish"} and not isinstance(exc, AIConfigError):
                return {"ok": False, "error": {"message": "AI 操作失败，请检查本机设置后重试。", "type": "AIError"}}
            return {
                "ok": False,
                "error": {
                    "message": str(exc),
                    "type": exc.__class__.__name__,
                },
            }

    def _dispatch(self, command: str, payload: dict[str, Any]) -> dict[str, Any]:
        if command in {"createReport", "openReport"}:
            # Render before switching. A malformed report must never redirect
            # subsequent edits from the still-visible document to a different one.
            candidate = copy(self)
            if command == "createReport":
                candidate._create_report(payload)
            else:
                candidate._open_report(Path(str(payload.get("path", ""))).expanduser())
            state = candidate._state()
            self.__dict__.update(vars(candidate))
            return state

        if command == "listReports":
            return self._state()

        if command == "exportDataBackup":
            backup_path = self._export_data_backup(Path(str(payload.get("path", ""))).expanduser())
            state = self._state()
            state["backup_path"] = str(backup_path)
            return state

        if command == "replaceReport":
            self._draft(WeeklyReport.from_dict(dict(payload.get("report", {}))))
            return self._state()

        if command == "saveCurrent":
            self._ensure_report_id()
            self._ensure_local()
            if self._saved_path and self._saved_path.is_file():
                self._history().snapshot(self.controller.storage.load_report(self._saved_path), "上次保存")
            self._bind_controller_to_app_directory()
            self.controller.save_current()
            self._saved()
            return self._state()

        if command == "saveAsNamed":
            self._ensure_report_id()
            self._bind_controller_to_app_directory()
            stem = str(payload.get("stem", "")).strip()
            if not stem:
                stem = next_version_stem(self.default_directory, self.controller.report.report_id)
            stem = _safe_stem(stem, required=True)
            self._require_unused(stem)
            version = deepcopy(self.controller.report)
            if self._saved_path:
                destination = base_pair_paths(self.default_directory, stem)[0].parent
                copy_report_images(version, self._saved_path.parent, destination)
            previous = self.controller.report
            self.controller.report = version
            try:
                self.controller.save_as_named_version(stem)
            except Exception:
                self.controller.report = previous
                raise
            self._saved()
            return self._state()

        if command == "exportReport":
            from WeekFlow.services.report_export import export_report

            path = Path(str(payload.get("path", "")))
            directory = self._saved_path.parent if self._saved_path else None
            return {"path": str(export_report(self.controller.report, directory, path))}

        if command == "listHistory":
            history = self._history().entries()
            if self._saved_path and self._saved_path.is_file() and self._has_draft:
                history.insert(0, {
                    "id": "saved", "label": "磁盘保存版",
                    "time": datetime.fromtimestamp(self._saved_path.stat().st_mtime).isoformat(" ", "seconds"),
                })
            return {**self._state(), "history": history}

        if command in {"viewHistory", "restoreHistory"}:
            entry_id = str(payload.get("id", ""))
            if entry_id == "saved" and self._saved_path:
                other = self.controller.storage.load_report(self._saved_path)
            else:
                other = self._history().load(entry_id)
            if command == "viewHistory":
                return {**self._state(), "history_markdown": render_markdown(other)}
            self._ensure_local()
            self._history().snapshot(self.controller.report, "恢复前")
            self._draft(other)
            return self._state()

        if command == "render":
            return self._state()

        if command == "suggestPolish":
            section_key = str(payload.get("section_key", "preview"))
            proposed = deepcopy(self.controller.report)
            self.ai_service.polish_current_section(
                proposed,
                section_key=section_key,
                project_index=payload.get("project_index"),
            )
            self._review = PolishReview(deepcopy(self.controller.report), proposed)
            return {**self._state(), "suggestions": self._review.changes()}

        if command == "applyPolish":
            if not self._review:
                raise ValueError("没有有效的建议，请重新润色。")
            merged = self._review.select(self.controller.report, payload.get("keys"))
            self._ensure_local()
            self._history().snapshot(self.controller.report, "AI 润色前")
            self._draft(merged)
            return self._state()

        if command == "discardPolish":
            self._review = None
            return self._state()

        if command == "configureAi":
            configure_ai()
            self._ai_status = ai_status()
            return self._state()

        if command == "testAi":
            message = self.ai_service.test_connection(self.controller.report)
            state = self._state()
            state["ai_test_message"] = message
            return state

        if command in {"importProjectImage", "removeProjectImage", "pasteProjectImage"}:
            project_index = payload.get("project_index")
            if type(project_index) is not int or not 0 <= project_index < len(self.controller.report.projects):
                raise ValueError("请先选择一个项目。")
            self._ensure_local()
            self._bind_controller_to_app_directory()
            if command == "pasteProjectImage":
                if not self._saved_path or not self.controller.current_json_path.is_file():
                    raise ValueError("请先保存周报，再粘贴截图。")
                relative = _paste_image(self.controller.current_json_path.parent, payload.get("data_url"))
                self.controller.report.projects[project_index].result_images.append(relative)
            elif command == "importProjectImage":
                self.controller.import_project_result_image(project_index, Path(str(payload.get("source_path", ""))))
            else:
                self.controller.remove_project_result_image(project_index, str(payload.get("relative_path", "")))
            self._draft(self.controller.report)
            return self._state()

        raise ValueError(f"Unsupported bridge command: {command}")

    def _history(self) -> ReportHistory:
        return ReportHistory(self.default_directory, self.controller.current_stem or "")

    def _require_unused(self, stem: str) -> None:
        paths = base_pair_paths(self.default_directory, stem)
        folder = paths[0].parent
        if (folder.resolve() != folder.absolute() or folder.exists()
                or (folder.parent / f"{stem}.json").exists()):
            raise ValueError("这个文件名已被使用，请换一个名称，原周报会保留。")

    def _create_report(self, payload: dict) -> None:
        defaults = week_defaults()
        report_id = str(payload.get("report_id", "")).strip() or defaults["report_id"]
        cycle = str(payload.get("cycle", "")).strip() or defaults["cycle"]
        topic = str(payload.get("topic", "")).strip()
        stem = _safe_stem(str(payload.get("stem", "")).strip() or report_id, required=True)
        self._require_unused(stem)
        target = base_pair_paths(self.default_directory, stem)[0]
        persist = payload.get("persist") is True
        if persist:
            # Publish the entire first save at once, including inherited images.
            # A failed write leaves the current editor and the requested name free.
            with TemporaryDirectory(dir=target.parent.parent, prefix=".new-") as temporary:
                root = Path(temporary)
                if root.resolve().parent != target.parent.parent.resolve():
                    raise ValueError("无法创建周报目录。")
                controller = self._new_controller(payload, stem, report_id, topic, cycle, root)
                controller.save_current()
                ReportHistory(root, stem).snapshot(controller.report, "新建周报")
                controller.current_json_path.parent.rename(target.parent)
        else:
            controller = self._new_controller(payload, stem, report_id, topic, cycle, self.default_directory)
        self.controller = controller
        self._has_draft = False
        self._saved_path = target if persist else None
        self._review = None
        self._last_snapshot = monotonic()
        if persist:
            self._bind_controller_to_app_directory()

    def _new_controller(self, payload: dict, stem: str, report_id: str, topic: str,
                        cycle: str, directory: Path) -> EditorController:
        source = payload.get("source_path")
        controller = EditorController(default_directory=directory)
        if source:
            path = Path(source).resolve()
            if not any(Path(row["path"]).resolve() == path for row in self._list_reports()):
                raise ValueError("请在文件列表中选择要继承的周报。")
            original = controller.storage.load_report(path)
            draft = None
            if path == base_pair_paths(self.default_directory, path.stem)[0].resolve():
                draft = ReportHistory(self.default_directory, path.stem).read_draft()
            controller.report = build_next_report(
                draft or original, report_id, topic, cycle, payload.get("options", {}), path.parent,
                base_pair_paths(directory, stem)[0].parent,
            )
            controller.mark_dirty()
        else:
            controller.create_new_report(report_id, cycle, topic)
        controller.current_stem = stem
        return controller

    def _open_report(self, path: Path) -> None:
        controller = EditorController(default_directory=self.default_directory)
        controller.load_from_json(path)
        stem = _safe_stem(controller.current_stem or "", required=True)
        target = base_pair_paths(self.default_directory, stem)[0]
        local = path.resolve() == target.resolve()
        if not local:
            original = stem
            version = 1
            while base_pair_paths(self.default_directory, stem)[0].parent.exists():
                version += 1
                stem = f"{original}-v{version}"
        controller.current_stem = stem
        draft = ReportHistory(self.default_directory, stem).read_draft() if local else None
        if draft:
            controller.report = draft
            controller.mark_dirty()
        self.controller = controller
        self._saved_path = path
        self._has_draft = draft is not None
        self._last_snapshot = 0 if draft is not None else monotonic()
        self._review = None
        self._bind_controller_to_app_directory()

    def _ensure_local(self) -> None:
        # On the first edit of an imported or legacy file, create a local
        # saved version. The recovered draft then has an entry on the home page.
        target = self.controller.current_json_path
        if not self._saved_path or not target or self._saved_path.resolve() == target.resolve():
            return
        if target.exists():
            raise ValueError("已有同名周报，请重新打开文件以免覆盖原文。")
        original = self.controller.storage.load_report(self._saved_path)
        copy_report_images(original, self._saved_path.parent, target.parent)
        self.controller.storage.save_report_pair(
            original, self.default_directory, self.controller.current_stem, render_markdown(original)
        )
        self._saved_path = target

    def _draft(self, report: WeeklyReport) -> None:
        self._review = None
        if self._saved_path:
            self._ensure_local()
            history = self._history()
            if self._has_draft and (not self._last_snapshot or monotonic() - self._last_snapshot >= 300):
                history.snapshot(self.controller.report, "自动保存")
                self._last_snapshot = monotonic()
            history.write_draft(report)
            self._has_draft = True
        self.controller.report = report
        self.controller.mark_dirty()

    def _saved(self) -> None:
        self._saved_path = self.controller.current_json_path
        self._review = None
        self._history().snapshot(self.controller.report, "手动保存")
        self._history().clear_draft()
        self._has_draft = False
        self._last_snapshot = monotonic()

    def _state(self) -> dict[str, Any]:
        report = self.controller.report
        markdown = self.controller.render_markdown()
        preview = build_preview_document(report, section_key="preview", theme_key=report.preview_theme)
        image_previews = {}
        if self._saved_path:
            preview = _local_preview(preview, self._saved_path.parent, image_previews)
        return {
            "report": report.to_dict(),
            "week_defaults": week_defaults(),
            "has_draft": self._has_draft,
            "image_previews": image_previews,
            "ai_status": self._ai_status,
            "title": render_title(report.report_id),
            "markdown": markdown,
            "preview_html": preview,
            "is_dirty": self.controller.is_dirty,
            "default_directory": str(self.default_directory),
            "current_json_path": _path_or_none(self.controller.current_json_path),
            "current_markdown_path": _path_or_none(self.controller.current_markdown_path),
            "current_stem": self.controller.current_stem,
            "available_reports": self._list_reports(),
        }

    def _ensure_report_id(self) -> None:
        if not self.controller.report.report_id.strip():
            raise ValueError("Report id is required before saving")

    def _ensure_data_tree(self) -> None:
        self.default_directory.mkdir(parents=True, exist_ok=True)
        (self.default_directory / "data").mkdir(parents=True, exist_ok=True)

    def _bind_controller_to_app_directory(self) -> None:
        self._ensure_data_tree()
        self.controller.default_directory = self.default_directory
        if self.controller.current_stem:
            json_path, markdown_path = base_pair_paths(
                self.default_directory,
                self.controller.current_stem,
            )
            self.controller.current_json_path = json_path
            self.controller.current_markdown_path = markdown_path

    def _list_reports(self) -> list[dict[str, Any]]:
        self._ensure_data_tree()
        reports: list[dict[str, Any]] = []
        data_dir = self.default_directory / "data"
        json_paths = list(data_dir.glob("*.json")) + list(data_dir.glob("*/*.json"))
        for json_path in sorted(json_paths, key=lambda path: path.stem.lower()):
            try:
                payload = json.loads(json_path.read_text(encoding="utf-8"))
                report = WeeklyReport.from_dict(payload)
            except Exception:
                report = WeeklyReport()
            reports.append(
                {
                    "stem": json_path.stem,
                    "name": json_path.name,
                    "path": str(json_path),
                    "report_id": report.report_id,
                    "topic": report.topic,
                    "cycle": report.cycle,
                    "has_draft": (json_path.parent.name == json_path.stem
                                  and (json_path.parent / ".history" / "draft.json").is_file()),
                    "modified_time": json_path.stat().st_mtime,
                }
            )
        return reports

    def _export_data_backup(self, backup_path: Path) -> Path:
        self._ensure_data_tree()
        if not str(backup_path).strip():
            raise ValueError("Backup path is required")
        if backup_path.suffix.lower() != ".zip":
            backup_path = backup_path.with_suffix(".zip")
        backup_path.parent.mkdir(parents=True, exist_ok=True)

        data_dir = self.default_directory / "data"
        backup_resolved = backup_path.resolve()
        with NamedTemporaryFile(dir=backup_path.parent, delete=False) as tmp:
            temporary = Path(tmp.name)
        try:
            with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.write(data_dir, "data/")
                for path in sorted(data_dir.rglob("*")):
                    if path.resolve() in {backup_resolved, temporary}:
                        continue
                    name = path.relative_to(self.default_directory).as_posix()
                    if path.is_file() and path.suffix.lower() == ".json":
                        # Old reports may still contain provider keys. Sanitize the
                        # copy only, preserving fields unknown to this version.
                        try:
                            data = json.loads(path.read_bytes())
                        except (ValueError, RecursionError):
                            raise ValueError(f"备份未完成，无法检查旧 AI 配置。请检查 {name}。") from None
                        if isinstance(data, dict) and "ai" in data:
                            del data["ai"]
                            archive.writestr(name, json.dumps(data, ensure_ascii=False, indent=2))
                            continue
                    archive.write(path, name)
            temporary.replace(backup_path)
        finally:
            temporary.unlink(missing_ok=True)
        return backup_path


@lru_cache(maxsize=24)
def _thumbnail(path: Path, modified_ns: int) -> str:
    # Cache by path and modification time so typing doesn't repeatedly decode images.
    reader = QImageReader(str(path))
    size = reader.size()
    if not size.isValid() or size.width() * size.height() > 48_000_000:
        return ""
    if max(size.width(), size.height()) > 900:
        reader.setScaledSize(size.scaled(900, 900, Qt.AspectRatioMode.KeepAspectRatio))
    reader.setAutoTransform(True)
    image = reader.read()
    if image.hasAlphaChannel():
        canvas = QImage(image.size(), QImage.Format.Format_RGB32)
        canvas.fill(Qt.GlobalColor.white)
        painter = QPainter(canvas)
        painter.drawImage(0, 0, image)
        painter.end()
        image = canvas
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if image.isNull() or not image.save(buffer, "JPEG", 84):
        return ""
    return "data:image/jpeg;base64," + bytes(buffer.data().toBase64()).decode("ascii")


def _local_preview(html: str, directory: Path, previews: dict | None = None) -> str:
    # A sandboxed srcdoc cannot resolve report-relative images. Keep thumbnails
    # in the local preview only, outside the Markdown and text sent to AI.
    def embed(match: re.Match) -> str:
        filename = unquote(match[1])
        if "/" in filename or "\\" in filename or ":" in filename:
            return match[0]
        path = directory / "figs" / filename
        if path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".gif"}:
            return match[0]
        try:
            if path.resolve().parent != directory.resolve() / "figs":
                return match[0]
            source = _thumbnail(path, path.stat().st_mtime_ns)
        except (OSError, RuntimeError):
            return match[0]
        if previews is not None and source:
            previews[f"figs/{filename}"] = source
        return f'<img src="{source}"' if source else match[0]

    return re.sub(r'<img src="figs/([^"]+)"', embed, html)


def _paste_image(directory: Path, data_url: Any) -> str:
    if not isinstance(data_url, str) or len(data_url) > 28_000_000:
        raise ValueError("截图过大或格式无效，请尝试较小的图片。")
    header, _, payload = data_url.partition(",")
    if not re.fullmatch(r"data:image/(?:png|jpeg|webp|bmp|gif);base64", header):
        raise ValueError("请粘贴一张图片。")
    buffer = QBuffer()
    try:
        buffer.setData(base64.b64decode(payload, validate=True))
    except ValueError:
        raise ValueError("图片数据不完整，请重新复制。") from None
    buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    reader = QImageReader(buffer)
    size = reader.size()
    if (bytes(reader.format()) not in {b"png", b"jpeg", b"webp", b"bmp", b"gif"}
            or not size.isValid() or size.width() * size.height() > 48_000_000):
        raise ValueError("无法读取截图，或截图尺寸过大。")
    reader.setAutoTransform(True)
    image = reader.read()
    figs = directory / "figs"
    if image.isNull() or figs.resolve() != figs.absolute():
        raise ValueError("无法保存截图，请检查图片和周报目录。")
    figs.mkdir(exist_ok=True)
    path = figs / f"截图-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:6]}.png"
    if not image.save(str(path), "PNG"):
        raise ValueError("截图写入失败，请检查剩余磁盘空间。")
    return f"figs/{path.name}"


def _safe_stem(raw: str, required: bool = False) -> str:
    stem = raw.strip()
    if not stem:
        if required:
            raise ValueError("File name is required")
        return ""
    invalid_chars = '<>:"/\\|?*'
    safe = "".join("-" if char in invalid_chars else char for char in stem).strip(" .")
    if not safe or ntpath.isreserved(safe):
        raise ValueError("File name is invalid")
    return safe


def _path_or_none(path: Path | None) -> str | None:
    return str(path) if path is not None else None


def _force_utf8_stdio() -> None:
    for stream_name in ("stdin", "stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def run_jsonl_bridge(default_directory: Path | None = None) -> int:
    _force_utf8_stdio()
    session = ElectronBridgeSession(default_directory=default_directory)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            response = {
                "ok": False,
                "error": {
                    "message": f"Invalid JSON bridge message: {exc}",
                    "type": "JSONDecodeError",
                },
            }
        else:
            response = session.handle(message)
        print(json.dumps(response, ensure_ascii=False), flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(argv if argv is not None else sys.argv[1:])
    default_directory = Path(args[0]) if args else Path.cwd()
    try:
        return run_jsonl_bridge(default_directory)
    except AIConfigError as exc:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": {"message": str(exc), "type": exc.__class__.__name__},
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
