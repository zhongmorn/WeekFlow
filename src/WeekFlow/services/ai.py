from __future__ import annotations

import json
import re
from typing import Any

from WeekFlow.models.report import WeeklyReport
from WeekFlow.services.ai_client import chat
from WeekFlow.services.ai_config import AIConfig, AIConfigError, load_ai_config
from WeekFlow.services.polish_style import load_style


_INVALID_REPLY = "AI 返回的内容不完整或格式有误。原文已保留，请重试。"


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise AIConfigError(_INVALID_REPLY)
    return result


def _parse_reply(content: str) -> dict[str, Any]:
    text = content.strip().removeprefix("\ufeff").strip()
    # A short introduction around a code fence is fine, but never fish
    # individual objects out of an array or a malformed larger response.
    fence = re.fullmatch(r"[^{}`\[\]]*```(?:json)?(.*)```[^{}`\[\]]*", text, re.I | re.S)
    if fence:
        text = fence.group(1)
    try:
        reply = json.loads(text, object_pairs_hook=_unique_object)
    except (ValueError, RecursionError):
        raise AIConfigError(_INVALID_REPLY) from None
    if not isinstance(reply, dict):
        raise AIConfigError(_INVALID_REPLY)
    return reply


def _validate_fields(expected: dict, reply: dict) -> None:
    """Check all fields against the input shape before modifying any report data."""
    if not isinstance(reply, dict) or reply.keys() != expected.keys():
        raise AIConfigError(_INVALID_REPLY)

    for key, original in expected.items():
        value = reply[key]
        if key == "id":
            if type(value) is not int or value != original:
                raise AIConfigError(_INVALID_REPLY)
        elif key in ("projects", "records", "todos", "achievements"):
            if not isinstance(value, list) or len(value) != len(original):
                raise AIConfigError(_INVALID_REPLY)
            if key == "achievements":
                reply[key] = [_clean_text(new, original=old) for old, new in zip(original, value)]
            else:
                for old_row, new_row in zip(original, value):
                    _validate_fields(old_row, new_row)
        else:
            reply[key] = _clean_text(value, original=original)


def _clean_text(value: Any, *, original: str) -> str:
    if not isinstance(value, str):
        raise AIConfigError(_INVALID_REPLY)
    if not original.strip():
        if value.strip():
            raise AIConfigError(_INVALID_REPLY)
        return original
    if not value.strip():
        raise AIConfigError(_INVALID_REPLY)
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise AIConfigError(_INVALID_REPLY) from None
    return value.strip()


def _text_fields(item: object, *fields: str) -> dict[str, str]:
    return {field: text for field in fields if (text := getattr(item, field)).strip()}


def _project_rows(report: WeeklyReport, project_index: int | None) -> list[dict[str, Any]]:
    rows = []
    for index, project in enumerate(report.projects):
        if project_index is not None and index != project_index:
            continue
        row: dict[str, Any] = _text_fields(project, "summary", "next_step", "issue")
        records = [
            {"id": i, **fields}
            for i, record in enumerate(project.records)
            if (fields := _text_fields(record, "change", "result"))
        ]
        if records:
            row["records"] = records
        if row:
            rows.append({"id": index, **row})
    return rows


def _polish_payload(report: WeeklyReport, section: str, project_index: int | None) -> dict[str, Any]:
    if section == "projects":
        if type(project_index) is not int or not 0 <= project_index < len(report.projects):
            raise AIConfigError("当前没有可润色的项目，请先选中一个项目。")
    elif section not in ("basic_info", "overview", "feeling", "results", "todos", "preview"):
        raise AIConfigError("当前板块暂不支持 AI 润色。")

    payload: dict[str, Any] = {}
    if section in ("basic_info", "preview") and report.one_line_summary.strip():
        payload["one_line_summary"] = report.one_line_summary
    if section in ("overview", "results", "preview") and any(item.strip() for item in report.achievements):
        payload["achievements"] = list(report.achievements)
    if section in ("feeling", "results", "preview") and report.feeling.strip():
        payload["feeling"] = report.feeling
    if section in ("projects", "preview"):
        projects = _project_rows(report, project_index if section == "projects" else None)
        if projects:
            payload["projects"] = projects
    if section in ("todos", "preview"):
        todos = [{"id": i, "text": todo.text} for i, todo in enumerate(report.todos) if todo.text.strip()]
        if todos:
            payload["todos"] = todos

    if not payload:
        raise AIConfigError("还没有可润色的文字，请先填写内容。")
    return payload


def _apply_polish(report: WeeklyReport, result: dict[str, Any]) -> None:
    # Row IDs are the original positions, already checked against the request.
    report.one_line_summary = result.get("one_line_summary", report.one_line_summary)
    report.achievements = result.get("achievements", report.achievements)
    report.feeling = result.get("feeling", report.feeling)
    for row in result.get("projects", []):
        project = report.projects[row["id"]]
        project.summary = row.get("summary", project.summary)
        project.next_step = row.get("next_step", project.next_step)
        project.issue = row.get("issue", project.issue)
        for entry in row.get("records", []):
            record = project.records[entry["id"]]
            record.change = entry.get("change", record.change)
            record.result = entry.get("result", record.result)
    for row in result.get("todos", []):
        report.todos[row["id"]].text = row["text"]


class AIService:
    def test_connection(self, report: WeeklyReport) -> str:
        content = self._chat(
            load_ai_config(),
            [
                {"role": "system", "content": "你是一个用于测试接口连通性的助手。"},
                {"role": "user", "content": "请只回复：连接成功"},
            ],
        )
        if not content.strip().startswith("连接成功"):
            raise AIConfigError("AI 接口已响应，但没有返回预期的测试内容。请检查接口设置。")
        return "连接成功"

    def polish_current_section(
        self,
        report: WeeklyReport,
        section_key: str,
        project_index: int | None = None,
    ) -> WeeklyReport:
        payload = _polish_payload(report, section_key, project_index)
        prompt = (
            "只润色输入中已有的文字，保留原意、语气、事实、数字和专有名词，不扩写或新增内容。"
            "保留所有字段、条目及其顺序，id 原样返回，空白保持不变。"
            "请只返回与输入结构一致的 JSON 对象，不要输出解释。\n\n"
            f"输入 JSON：\n{json.dumps(payload, ensure_ascii=False)}"
        )
        content = self._chat(
            load_ai_config(),
            [
                {"role": "system", "content": load_style().prompt()},
                {"role": "user", "content": prompt},
            ],
        )
        result = _parse_reply(content)
        _validate_fields(payload, result)
        _apply_polish(report, result)
        return report

    def polish_report(self, report: WeeklyReport) -> WeeklyReport:
        return self.polish_current_section(report, "preview")

    def _chat(self, config: AIConfig, messages: list[dict[str, str]]) -> str:
        return chat(config, messages)
