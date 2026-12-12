"""Create a fresh weekly report from selected parts of a saved report."""
from __future__ import annotations

import ntpath
import shutil
from contextlib import suppress
from datetime import date, timedelta
from pathlib import Path

from WeekFlow.models.report import ProjectItem, TodoItem, WeeklyReport
from WeekFlow.services.templates import build_report_template


_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}


def week_defaults(today: date | None = None) -> dict[str, str]:
    today = today or date.today()
    year, week, weekday = today.isocalendar()
    monday = today - timedelta(days=weekday - 1)
    sunday = monday + timedelta(days=6)
    return {
        "report_id": f"{year % 100:02d}{week:02d}",
        "cycle": f"{monday:%Y.%m.%d} - {sunday:%Y.%m.%d}",
        "stem": f"{year:04d}-W{week:02d}",
    }


def _copy_image(source: Path, destination: Path) -> str:
    destination.mkdir(parents=True, exist_ok=True)
    # Exclusive creation protects pre-existing images, including name collisions.
    index = 1
    with source.open("rb") as src:
        while True:
            name = source.name if index == 1 else f"{source.stem}-{index}{source.suffix}"
            output = destination / name
            try:
                stream = output.open("xb")
            except FileExistsError:
                index += 1
                continue
            try:
                with stream:
                    shutil.copyfileobj(src, stream)
            except OSError:
                output.unlink(missing_ok=True)
                raise
            return f"figs/{name}"


def _inherit_images(
    paths: list[str], source_dir: Path, dest_dir: Path, copied: dict[Path, str]
) -> list[str]:
    result = []
    for raw in paths:
        parts = raw.replace("\\", "/").split("/")
        if len(parts) != 2 or parts[0] != "figs":
            continue
        if ntpath.basename(parts[1]) != parts[1] or ntpath.isreserved(parts[1]):
            continue
        path = source_dir / "figs" / parts[1]
        if path.suffix.lower() not in _IMAGE_SUFFIXES or path.resolve() != path or not path.is_file():
            continue
        if path not in copied:
            copied[path] = _copy_image(path, dest_dir / "figs")
        if copied[path] not in result:
            result.append(copied[path])
    return result


def copy_report_images(report: WeeklyReport, source_dir: Path, dest_dir: Path) -> None:
    """Keep images available when a whole report is saved in another directory."""
    source_dir = source_dir.absolute()
    dest_dir = dest_dir.absolute()
    if source_dir.resolve() == dest_dir.resolve():
        return
    if (dest_dir / "figs").resolve() != dest_dir / "figs":
        raise ValueError("周报图片目录不能指向其他位置。")
    copied: dict[Path, str] = {}
    for project in report.projects:
        _inherit_images(project.result_images, source_dir, dest_dir, copied)
    for project in report.projects:
        # Retain the references for missing images so they can be restored.
        project.result_images = [
            copied.get(source_dir / raw.replace("\\", "/"), raw) for raw in project.result_images
        ]


def build_next_report(
    source: WeeklyReport,
    report_id: str,
    topic: str,
    cycle: str,
    options: dict,
    source_dir: Path,
    dest_dir: Path,
) -> WeeklyReport:
    for option in ("projects", "todos", "plans", "images", "feeling"):
        if option in options and not isinstance(options[option], bool):
            raise ValueError("继承选项必须为开关。")

    source_dir = Path(source_dir).absolute()
    dest_dir = Path(dest_dir).absolute()
    if source_dir.resolve() == dest_dir.resolve():
        raise ValueError("请为新周报选择不同的文件名。")

    report = build_report_template(report_id=report_id, topic=topic.strip() or source.topic, cycle=cycle)
    report.preview_theme = source.preview_theme
    if options.get("feeling", False):
        report.feeling = source.feeling

    if options.get("projects", True):
        images = options.get("images", False)
        if images and (dest_dir / "figs").resolve() != dest_dir / "figs":
            raise ValueError("新周报的图片目录不能指向其他位置。")
        copied: dict[Path, str] = {}
        projects = []
        new_directory = images and not dest_dir.exists()
        try:
            for old in source.projects:
                paths = _inherit_images(old.result_images, source_dir, dest_dir, copied) if images else []
                if old.name.strip() or paths:
                    projects.append(ProjectItem(name=old.name, result_images=paths))
        except OSError:
            for created in copied.values():
                (dest_dir / created).unlink(missing_ok=True)
            if new_directory:
                # The new-report form rejects an existing folder, so allow retry.
                with suppress(OSError):
                    (dest_dir / "figs").rmdir()
                    dest_dir.rmdir()
            raise
        if projects:
            report.projects = projects

    seen = set()

    def add_task(text: str) -> None:
        text = text.strip()
        if text and text not in seen:
            seen.add(text)
            report.todos.append(TodoItem(text=text))

    if options.get("todos", True):
        for item in source.todos:
            if not item.done:
                add_task(item.text)
    if options.get("plans", True):
        for project in source.projects:
            step = project.next_step.strip()
            name = project.name.strip()
            if step and step not in seen:
                add_task(f"{name}：{step}" if name and not step.startswith(f"{name}：") else step)
    return report
