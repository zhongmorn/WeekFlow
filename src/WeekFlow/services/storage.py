from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from WeekFlow.models.report import WeeklyReport
from WeekFlow.services.versioning import base_pair_paths, next_version_stem


def _write_text(path: Path, text: str) -> None:
    stream = NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


class ReportStorage:
    def load_report(self, json_path: Path) -> WeeklyReport:
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        return WeeklyReport.from_dict(payload)

    def save_report_pair(
        self,
        report: WeeklyReport,
        directory: Path,
        stem: str,
        markdown: str,
    ) -> tuple[Path, Path]:
        json_path, markdown_path = base_pair_paths(directory, stem)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        (json_path.parent / "figs").mkdir(parents=True, exist_ok=True)
        # Commit the editable JSON last. A locked Markdown document must not
        # replace the previous saved report or discard the draft.
        data = json.dumps(report.to_dict(), ensure_ascii=False, indent=2)
        _write_text(markdown_path, markdown)
        _write_text(json_path, data)
        return json_path, markdown_path

    def save_report_as_new_version(
        self,
        report: WeeklyReport,
        directory: Path,
        base_stem: str,
        markdown: str,
    ) -> tuple[Path, Path]:
        stem = next_version_stem(directory, base_stem)
        return self.save_report_pair(
            report=report,
            directory=directory,
            stem=stem,
            markdown=markdown,
        )
