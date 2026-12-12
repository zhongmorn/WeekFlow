from __future__ import annotations

from WeekFlow.models.report import ProjectItem, WeeklyReport


def build_report_template(report_id: str, cycle: str = "", topic: str = "") -> WeeklyReport:
    return WeeklyReport(
        report_id=report_id,
        cycle=cycle,
        topic=topic,
        preview_theme="report",
        one_line_summary="",
        overview={
            "mainline": "",
            "mainlines": [],
            "judgment": "",
            "focus": "",
        },
        projects=[ProjectItem()],
        achievements=[],
        todos=[],
        feeling="",
    )
