"""Compare an immutable source draft and a validated AI result, one section at a time."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from WeekFlow.models.report import ProjectItem, WeeklyReport


def _project_text(project: ProjectItem) -> str:
    lines = [
        f"{name}　{value}" for name, value in (
            ("本周推进", project.summary), ("下一步", project.next_step), ("结果说明", project.issue),
        ) if value
    ]
    for index, row in enumerate(project.records, 1):
        if row.change or row.result:
            lines.append(f"流水 {index}　" + " → ".join(v for v in (row.change, row.result) if v))
    return "\n\n".join(lines)


def _sections(report: WeeklyReport) -> dict[str, tuple[str, str]]:
    sections = {
        "one_line_summary": ("总结", report.one_line_summary),
        "achievements": ("本周成果", "\n".join(f"• {text}" for text in report.achievements if text)),
        "feeling": ("本周感受", report.feeling),
    }
    for index, project in enumerate(report.projects):
        sections[f"project-{index}"] = (f"项目 {index + 1} · {project.name or '未命名'}", _project_text(project))
    sections["todos"] = ("待跟进事项", "\n".join(
        f"{'☑' if todo.done else '☐'} {todo.text}" for todo in report.todos if todo.text
    ))
    return sections


@dataclass
class PolishReview:
    original: WeeklyReport
    proposed: WeeklyReport

    def changes(self) -> list[dict[str, str]]:
        after = _sections(self.proposed)
        return [
            {"key": key, "label": label, "before": text, "after": after[key][1]}
            for key, (label, text) in _sections(self.original).items()
            if text != after[key][1]
        ]

    def select(self, current: WeeklyReport, keys: Any) -> WeeklyReport:
        if current != self.original:
            raise ValueError("周报已有新内容，请重新润色。")
        changed = {entry["key"] for entry in self.changes()}
        if not isinstance(keys, list) or not keys or not all(isinstance(k, str) and k in changed for k in keys):
            raise ValueError("请勾选要采用的修改。")
        result = deepcopy(current)
        for key in keys:
            if key.startswith("project-"):
                index = int(key.split("-")[1])
                result.projects[index] = deepcopy(self.proposed.projects[index])
            else:
                setattr(result, key, deepcopy(getattr(self.proposed, key)))
        return result
