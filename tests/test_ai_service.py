import json
from copy import deepcopy
from unittest.mock import Mock

import pytest

from WeekFlow.models.report import ProjectItem, RecordItem, TodoItem, WeeklyReport
from WeekFlow.services import ai
from WeekFlow.services.ai import AIConfigError, AIService
from WeekFlow.services.ai_config import AIConfig, DEFAULT_SYSTEM_PROMPT


@pytest.fixture
def gateway(monkeypatch):
    config = AIConfig(base_url="https://gateway.test/openai_passthrough/v1", api_key="test-key")
    monkeypatch.setattr(ai, "load_ai_config", lambda: config)
    chat = Mock(return_value="连接成功")
    monkeypatch.setattr(ai, "chat", chat)
    return chat


def test_ai_service_requires_backend_configuration(monkeypatch, gateway):
    def missing_config():
        raise AIConfigError("请先配置 AI 网关。")

    monkeypatch.setattr(ai, "load_ai_config", missing_config)
    with pytest.raises(AIConfigError, match="AI 网关"):
        AIService().test_connection(WeeklyReport())

    gateway.assert_not_called()


def test_connection_does_not_send_report_or_echo_raw_response(gateway):
    report = WeeklyReport(topic="客户的私密资料")
    gateway.return_value = "连接成功！其他不应显示的内容"

    assert AIService().test_connection(report) == "连接成功"

    config, messages = gateway.call_args.args
    assert config.api_key == "test-key"
    assert report.topic not in str(messages)
    assert "test-key" not in str(messages)


def test_unexpected_test_response_does_not_mark_gateway_ready(gateway):
    gateway.return_value = "无法连接，敏感信息"
    with pytest.raises(AIConfigError) as error:
        AIService().test_connection(WeeklyReport())
    assert "敏感信息" not in str(error.value)


def test_ai_service_summarizes_basic_info_from_full_report(gateway):
    report = WeeklyReport(
        topic="社区活动筹备",
        achievements=["完成了志愿者分工表", "整理了活动物资清单"],
        projects=[ProjectItem(name="项目 A", summary="完善报名说明", next_step="继续确认现场安排")],
    )
    gateway.return_value = ' \ufeff```JSON\n{"one_line_summary": " 集中整理了活动安排与资料信息。 "}\n```\n'

    polished = AIService().polish_current_section(report, section_key="basic_info")

    assert polished is report
    assert polished.one_line_summary == "集中整理了活动安排与资料信息。"
    messages = gateway.call_args.args[1]
    assert messages[0] == {"role": "system", "content": DEFAULT_SYSTEM_PROMPT}
    prompt_text = messages[1]["content"]
    assert "当前 Markdown" in prompt_text
    assert "精炼成一句总结" in prompt_text
    assert "## 项目进展" in prompt_text
    assert "项目 A" in prompt_text
    assert "完成了志愿者分工表" in prompt_text


def test_ai_service_polishes_feeling_as_segmented_emotional_reflection(gateway):
    report = WeeklyReport(feeling="这周推进很累，但把关键问题理顺了。")
    gateway.return_value = json.dumps({"feeling": "这周推进并不轻松，但关键问题终于被理顺。\n\n接下来更需要稳住节奏。"})

    polished = AIService().polish_current_section(report, section_key="feeling")

    assert "\n\n" in polished.feeling
    prompt_text = gateway.call_args.args[1][1]["content"]
    assert "偏向复盘和情绪表达" in prompt_text
    assert "分成 2-3 段" in prompt_text


def test_short_preamble_and_fenced_json_with_multiline_summary(gateway):
    report = WeeklyReport(topic="整理资料")
    gateway.return_value = '总结如下：\n```json\n{"one_line_summary":"整理资料，\\n完成归档。"}\n```'
    AIService().polish_current_section(report, "basic_info")
    assert report.one_line_summary == "整理资料， 完成归档。"


def test_ai_service_polishes_weekly_results(gateway):
    report = WeeklyReport(achievements=["旧成果", "", "旧说明"])
    gateway.return_value = json.dumps({"achievements": ["新成果", "", "新说明"]})

    AIService().polish_current_section(report, section_key="overview")

    assert report.achievements == ["新成果", "", "新说明"]


def test_ai_keeps_empty_todo_placeholders_and_status(gateway):
    report = WeeklyReport(todos=[TodoItem(done=True, text="旧待办"), TodoItem(text="  ")])
    gateway.return_value = json.dumps({"todos": [{"id": 0, "text": "新待办"}, {"id": 1, "text": ""}]})

    AIService().polish_current_section(report, "todos")

    assert report.todos == [TodoItem(done=True, text="新待办"), TodoItem(text="  ")]


@pytest.mark.parametrize(
    "section, result",
    [
        ("overview", {"achievements": ["新增成果"]}),
        ("projects", {"summary": "新增内容", "next_step": ""}),
        ("todos", {"todos": [{"id": 0, "text": "新增待办"}]}),
    ],
)
def test_empty_placeholders_cannot_be_filled_by_polishing(gateway, section, result):
    report = WeeklyReport(projects=[ProjectItem()], achievements=[""], todos=[TodoItem()])
    before = deepcopy(report)
    gateway.return_value = json.dumps(result)

    with pytest.raises(AIConfigError):
        AIService().polish_current_section(report, section, project_index=0)

    assert report == before


def test_ai_service_keeps_project_result_details_when_polishing(gateway):
    report = WeeklyReport(
        projects=[
            ProjectItem(
                name="项目 A",
                summary="原文",
                issue="已有成果",
                next_step="计划",
                result_images=["figs/result-001.png"],
                records=[RecordItem(name="进展记录")],
            ),
            ProjectItem(name="项目 B"),
        ]
    )
    gateway.return_value = json.dumps({"summary": "新内容", "next_step": "新计划"})

    AIService().polish_current_section(report, section_key="projects", project_index=0)

    assert report.projects[0].name == "项目 A"
    assert report.projects[0].summary == "新内容"
    assert report.projects[0].next_step == "新计划"
    assert report.projects[0].issue == "已有成果"
    assert report.projects[0].result_images == ["figs/result-001.png"]
    assert report.projects[0].records[0].name == "进展记录"
    assert report.projects[1] == ProjectItem(name="项目 B")


@pytest.mark.parametrize(
    "response",
    [
        "",
        "这是不能显示的原始返回",
        '{"feeling":"这是不能显示的原始返回"',
        '{"feeling":"第一段","feeling":"第二段"}',
        '{"feeling":"第一段"}\n{"feeling":"第二段"}',
        '[{"feeling":"嵌套对象"}]',
        "{}",
        '{"other": "错误字段"}',
        '{"feeling": "内容", "error": "错误字段"}',
        '{"feeling": null}',
        '{"feeling": "   "}',
        '{"feeling": ["错误类型"]}',
        '{"feeling": "\\ud800"}',
    ],
)
def test_malformed_reply_never_overwrites_or_leaks_content(gateway, response):
    report = WeeklyReport(feeling="私密原文")
    gateway.return_value = response

    with pytest.raises(AIConfigError) as error:
        AIService().polish_current_section(report, "feeling")

    assert "原始返回" not in str(error.value)
    assert "私密原文" not in str(error.value)
    assert report.feeling == "私密原文"


@pytest.mark.parametrize(
    "section, response",
    [
        ("basic_info", {"one_line_summary": None}),
        ("basic_info", {"one_line_summary": ""}),
        ("projects", {"summary": "新摘要", "next_step": 42}),
        ("overview", {"achievements": []}),
        ("overview", {"achievements": ["新成果", "新增成果"]}),
        ("overview", {"achievements": "字符串"}),
        ("todos", {"todos": [{"id": 0, "text": "只返回一条"}]}),
        ("todos", {"todos": [{"id": 1, "text": "第二条"}, {"id": 0, "text": "第一条"}]}),
        ("todos", {"todos": [{"id": 0, "text": ""}, {"id": 1, "text": "第二条"}]}),
    ],
)
def test_invalid_section_reply_keeps_report(gateway, section, response):
    report = _sample_report()
    before = deepcopy(report)
    gateway.return_value = json.dumps(response)

    with pytest.raises(AIConfigError):
        AIService().polish_current_section(report, section, project_index=0)

    assert report == before


def _sample_report():
    return WeeklyReport(
        one_line_summary="原总结",
        achievements=["原成果"],
        projects=[
            ProjectItem(name="项目 A", summary="原进展", issue="原结果", next_step="原计划"),
            ProjectItem(name="项目 B", summary="原进展 B"),
        ],
        todos=[TodoItem(done=True, text="原待办"), TodoItem(done=False, text="原待办 B")],
        feeling="原感受",
    )


def _polished_payload():
    return {
        "one_line_summary": "新总结",
        "achievements": ["新成果"],
        "projects": [
            {"id": 0, "name": "项目 A", "summary": "新进展", "next_step": "新计划"},
            {"id": 1, "name": "项目 B", "summary": "新进展 B", "next_step": ""},
        ],
        "todos": [{"id": 0, "text": "新待办"}, {"id": 1, "text": "新待办 B"}],
        "feeling": "新感受",
    }


def test_polish_report_keeps_todo_status_and_untouched_project_data(gateway):
    report = _sample_report()
    gateway.return_value = json.dumps(_polished_payload())

    AIService().polish_current_section(report, "preview")

    assert report.one_line_summary == "新总结"
    assert report.feeling == "新感受"
    assert report.achievements == ["新成果"]
    assert report.projects[0] == ProjectItem(name="项目 A", summary="新进展", issue="原结果", next_step="新计划")
    assert report.projects[1] == ProjectItem(name="项目 B", summary="新进展 B")
    assert report.todos == [TodoItem(done=True, text="新待办"), TodoItem(done=False, text="新待办 B")]
    gateway.assert_called_once()
    prompt = gateway.call_args.args[1][1]["content"]
    assert '"id": 0' in prompt
    assert '"id": 1' in prompt


@pytest.mark.parametrize(
    "mutate",
    [
        lambda body: body["projects"].pop(),
        lambda body: body["projects"].reverse(),
        lambda body: body["projects"][1].update(name="其他项目"),
        lambda body: body["projects"][1].update(next_step="凭空补充"),
        lambda body: body["todos"][1].update(id=0),
        lambda body: body["todos"][1].update(id=True),
        lambda body: body["todos"][1].update(text=None),
        lambda body: body.pop("feeling"),
        lambda body: body.update(feeling=" "),
    ],
)
def test_polish_report_validates_every_field_before_updating(gateway, mutate):
    report = _sample_report()
    before = deepcopy(report)
    payload = _polished_payload()
    mutate(payload)
    gateway.return_value = json.dumps(payload)

    with pytest.raises(AIConfigError):
        AIService().polish_report(report)

    assert report == before
