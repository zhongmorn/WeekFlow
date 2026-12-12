import json
from copy import deepcopy
from unittest.mock import Mock

import pytest

from WeekFlow.models.report import ProjectItem, RecordItem, TodoItem, WeeklyReport
from WeekFlow.services import ai
from WeekFlow.services.ai import AIConfigError, AIService
from WeekFlow.services.ai_config import AIConfig, DEFAULT_SYSTEM_PROMPT
from WeekFlow.services.polish_style import PolishStyle


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(ai, "load_style", PolishStyle)
    config = AIConfig(base_url="https://api.example.test/v1", api_key="fixture-key", model="fixture-model")
    monkeypatch.setattr(ai, "load_ai_config", lambda: config)
    chat = Mock(return_value="连接成功")
    monkeypatch.setattr(ai, "chat", chat)
    return chat


def _sample_report():
    return WeeklyReport(
        report_id="2601",
        topic="内部标题",
        one_line_summary="原总结",
        achievements=["原成果", "", "原说明"],
        projects=[
            ProjectItem(name="项目 A", summary="原进展", issue="原结果", next_step="原计划"),
            ProjectItem(name="未填写的项目"),
            ProjectItem(
                name="项目 B",
                summary="原进展 B",
                result_images=["figs/private.png"],
                records=[
                    RecordItem(name="日志标题", date="2026-12-11", time="08:59", change="原变化", result="原结果 B"),
                    RecordItem(name="未填写的记录"),
                    RecordItem(change="原修改"),
                ],
            ),
        ],
        todos=[TodoItem(done=True, text="原待办"), TodoItem(text="  "), TodoItem(text="原待办 B")],
        feeling="原感受",
    )


def _payload(prefix):
    return {
        "one_line_summary": f"{prefix}总结",
        "achievements": [f"{prefix}成果", "", f"{prefix}说明"],
        "projects": [
            {"id": 0, "summary": f"{prefix}进展", "issue": f"{prefix}结果", "next_step": f"{prefix}计划"},
            {
                "id": 2,
                "summary": f"{prefix}进展 B",
                "records": [
                    {"id": 0, "change": f"{prefix}变化", "result": f"{prefix}结果 B"},
                    {"id": 2, "change": f"{prefix}修改"},
                ],
            },
        ],
        "todos": [{"id": 0, "text": f"{prefix}待办"}, {"id": 2, "text": f"{prefix}待办 B"}],
        "feeling": f"{prefix}感受",
    }


def _sent_payload(client):
    client.assert_called_once()
    config, messages = client.call_args.args
    assert config.api_key == "fixture-key"
    assert config.model == "fixture-model"
    assert len(messages) == 2
    assert messages[0] == {"role": "system", "content": DEFAULT_SYSTEM_PROMPT}
    assert messages[1]["role"] == "user"
    assert "fixture-key" not in str(messages)
    prompt, body = messages[1]["content"].split("输入 JSON：\n", maxsplit=1)
    assert "润色" in prompt
    assert "分成" not in prompt
    assert "提炼" not in prompt
    assert "Markdown" not in prompt
    return json.loads(body)


def test_ai_service_requires_backend_configuration(monkeypatch, client):
    def missing_config():
        raise AIConfigError("请先配置 AI 接口。")

    monkeypatch.setattr(ai, "load_ai_config", missing_config)
    with pytest.raises(AIConfigError, match="AI 接口"):
        AIService().test_connection(WeeklyReport())

    client.assert_not_called()


def test_connection_does_not_send_report_or_echo_raw_response(client):
    report = _sample_report()
    client.return_value = "连接成功！其他不应显示的内容"

    assert AIService().test_connection(report) == "连接成功"

    _, messages = client.call_args.args
    assert report.topic not in str(messages)
    assert report.one_line_summary not in str(messages)
    assert "fixture-key" not in str(messages)


def test_unexpected_test_response_does_not_mark_client_ready(client):
    client.return_value = "无法连接，敏感信息"
    with pytest.raises(AIConfigError) as error:
        AIService().test_connection(WeeklyReport())
    assert "敏感信息" not in str(error.value)


@pytest.mark.parametrize(
    "section, fields",
    [
        ("basic_info", ["one_line_summary"]),
        ("overview", ["achievements"]),
        ("feeling", ["feeling"]),
        ("results", ["achievements", "feeling"]),
    ],
)
def test_each_section_only_polishes_existing_text_in_selected_fields(client, section, fields):
    report = _sample_report()
    expected = deepcopy(report)
    changes = {field: _payload("新")[field] for field in fields}
    for field, value in changes.items():
        setattr(expected, field, value)
    client.return_value = json.dumps(changes)

    assert AIService().polish_current_section(report, section) is report

    assert _sent_payload(client) == {field: _payload("原")[field] for field in fields}
    assert report == expected


def test_fenced_json_for_summary_uses_only_original_summary(client):
    report = _sample_report()
    client.return_value = ' \ufeff```JSON\n{"one_line_summary": " 新总结 "}\n```\n'

    AIService().polish_current_section(report, section_key="basic_info")

    assert report.one_line_summary == "新总结"
    assert _sent_payload(client) == {"one_line_summary": "原总结"}


def test_results_can_polish_only_feeling_and_keep_user_paragraphs(client):
    report = WeeklyReport(feeling="原感受\n\n原思考", achievements=["", " "])
    client.return_value = '润色如下：\n```json\n{"feeling":"新感受\\n\\n新思考"}\n```'

    AIService().polish_current_section(report, "results")

    assert report.feeling == "新感受\n\n新思考"
    assert report.achievements == ["", " "]
    assert _sent_payload(client) == {"feeling": "原感受\n\n原思考"}


def test_ai_keeps_empty_todo_placeholders_and_status(client):
    report = _sample_report()
    client.return_value = json.dumps({"todos": _payload("新")["todos"]})

    AIService().polish_current_section(report, "todos")

    assert report.todos == [TodoItem(done=True, text="新待办"), TodoItem(text="  "), TodoItem(text="新待办 B")]
    assert _sent_payload(client) == {"todos": _payload("原")["todos"]}


def test_ai_service_polishes_current_project_and_records_only(client):
    report = _sample_report()
    expected = deepcopy(report)
    expected.projects[2].summary = "新进展 B"
    expected.projects[2].records[0].change = "新变化"
    expected.projects[2].records[0].result = "新结果 B"
    expected.projects[2].records[2].change = "新修改"
    client.return_value = json.dumps({"projects": [_payload("新")["projects"][1]]})

    AIService().polish_current_section(report, section_key="projects", project_index=2)

    assert report == expected
    assert _sent_payload(client) == {"projects": [_payload("原")["projects"][1]]}


def test_only_record_text_is_enough_to_polish_a_project(client):
    report = WeeklyReport(projects=[ProjectItem(records=[RecordItem(result="原结果")])])
    payload = {"projects": [{"id": 0, "records": [{"id": 0, "result": "原结果"}]}]}
    client.return_value = json.dumps({"projects": [{"id": 0, "records": [{"id": 0, "result": "新结果"}]}]})
    AIService().polish_current_section(report, "projects", 0)
    assert _sent_payload(client) == payload
    assert report.projects[0].records[0].result == "新结果"


@pytest.mark.parametrize("section", ["basic_info", "feeling", "overview", "results", "projects", "todos", "preview"])
def test_empty_sections_do_not_generate_text_or_request_configuration(client, monkeypatch, section):
    report = WeeklyReport(
        topic="有效标题",
        one_line_summary="  ",
        projects=[ProjectItem(name="项目 A", records=[RecordItem(name="日志标题")], result_images=["figs/a.png"])],
        achievements=["", "\t"],
        todos=[TodoItem(done=True)],
        feeling="\n",
    )
    if section not in ("preview", "projects"):
        report.projects[0].summary = "其他段落也不应发送"
    before = deepcopy(report)
    config = Mock(side_effect=AssertionError("不应读取接口配置"))
    monkeypatch.setattr(ai, "load_ai_config", config)

    with pytest.raises(AIConfigError, match="润色"):
        AIService().polish_current_section(report, section, project_index=0)

    assert report == before
    config.assert_not_called()
    client.assert_not_called()


@pytest.mark.parametrize("index", [None, -1, 3, True])
def test_invalid_project_selection_does_not_request_ai(client, index):
    with pytest.raises(AIConfigError):
        AIService().polish_current_section(_sample_report(), "projects", index)
    client.assert_not_called()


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
def test_malformed_reply_never_overwrites_or_leaks_content(client, response):
    report = WeeklyReport(feeling="私密原文")
    client.return_value = response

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
        ("overview", {"achievements": []}),
        ("overview", {"achievements": ["新成果", "", "新说明", "新增成果"]}),
        ("overview", {"achievements": ["新成果", "填充空白", "新说明"]}),
        ("overview", {"achievements": "字符串"}),
        ("results", {"achievements": ["新成果", "", "新说明"], "feeling": ""}),
        ("todos", {"todos": [{"id": 0, "text": "只返回一条"}]}),
        ("todos", {"todos": [{"id": 2, "text": "第二条"}, {"id": 0, "text": "第一条"}]}),
        ("todos", {"todos": [{"id": 0, "text": ""}, {"id": 2, "text": "第二条"}]}),
    ],
)
def test_invalid_section_reply_keeps_report(client, section, response):
    report = _sample_report()
    before = deepcopy(report)
    client.return_value = json.dumps(response)

    with pytest.raises(AIConfigError):
        AIService().polish_current_section(report, section)

    assert report == before


def test_polish_report_keeps_status_names_dates_paths_and_placeholders(client):
    report = _sample_report()
    client.return_value = json.dumps(_payload("新"))

    AIService().polish_current_section(report, "preview")

    assert _sent_payload(client) == _payload("原")
    expected = _sample_report()
    expected.one_line_summary = "新总结"
    expected.feeling = "新感受"
    expected.achievements = ["新成果", "", "新说明"]
    expected.projects[0] = ProjectItem(name="项目 A", summary="新进展", issue="新结果", next_step="新计划")
    expected.projects[2].summary = "新进展 B"
    expected.projects[2].records[0].change = "新变化"
    expected.projects[2].records[0].result = "新结果 B"
    expected.projects[2].records[2].change = "新修改"
    expected.todos[0].text = "新待办"
    expected.todos[2].text = "新待办 B"
    assert report == expected


@pytest.mark.parametrize(
    "mutate",
    [
        lambda body: body["projects"].pop(),
        lambda body: body["projects"].reverse(),
        lambda body: body["projects"][1].update(name="其他项目"),
        lambda body: body["projects"][1].update(next_step="凭空补充"),
        lambda body: body["projects"][1]["records"].reverse(),
        lambda body: body["projects"][1]["records"][0].update(date="今天"),
        lambda body: body["projects"][1]["records"][1].update(change=None),
        lambda body: body["todos"][1].update(id=0),
        lambda body: body["todos"][1].update(id=True),
        lambda body: body["todos"][1].update(text=None),
        lambda body: body.pop("feeling"),
        lambda body: body.update(feeling=" "),
    ],
)
def test_polish_report_validates_every_field_before_updating(client, mutate):
    report = _sample_report()
    before = deepcopy(report)
    payload = _payload("新")
    mutate(payload)
    client.return_value = json.dumps(payload)

    with pytest.raises(AIConfigError):
        AIService().polish_report(report)

    assert report == before
