from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import threading

import pytest

from WeekFlow.electron_bridge import ElectronBridgeSession
from WeekFlow.services import ai_client
from WeekFlow.services import polish_style
from WeekFlow.services.ai_config import AIConfig, AIConfigError, CHAT_PATH, RESPONSES_PATH
from WeekFlow.models.report import ProjectItem, RecordItem, TodoItem, WeeklyReport


BASE_PATH = "/custom/v1"
MODEL = "sample-model"


@pytest.fixture
def api(monkeypatch, tmp_path):
    """Real loopback HTTP, no upstream credentials and no report files."""
    monkeypatch.setattr(polish_style, "_preferences_path", lambda: tmp_path / "preferences.json")
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            server.requests.append((self.path, self.headers.get("Authorization"), payload))
            self.send_response(server.code)
            if 300 <= server.code < 400:
                self.send_header("Location", url + "/responses")
            self.end_headers()
            self.wfile.write(server.body)

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.requests = []
        server.code = 200
        server.body = b""
        url = f"http://127.0.0.1:{server.server_port}{BASE_PATH}"
        server.url = url
        monkeypatch.setenv("WEEKFLOW_AI_BASE_URL", url)
        monkeypatch.setenv("WEEKFLOW_AI_API_KEY", "api-fixture")
        monkeypatch.setenv("WEEKFLOW_AI_MODEL", MODEL)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join(timeout=5)


@pytest.mark.parametrize("operation", ["", "/chat/completions", "/responses"])
def test_bridge_connection_and_polish_over_http(tmp_path, api, operation, monkeypatch):
    monkeypatch.setenv("WEEKFLOW_AI_BASE_URL", api.url + operation)
    polish_style.PolishStyle("技术汇报", "轻度", "保留原有分段和叙述顺序").save()
    session = ElectronBridgeSession(tmp_path)
    session.handle({"type": "createReport", "payload": {"topic": "内部主题", "report_id": "01"}})
    session.controller.report.one_line_summary = "整理完本星期的工作了"
    responses = operation == "/responses"

    def reply(text):
        if responses:
            body = {"status": "completed", "output": [
                {"type": "reasoning", "content": [{"text": "ignore"}]},
                {"type": "message", "content": [{"type": "output_text", "text": text}]},
            ]}
        else:
            body = {"choices": [{"message": {"content": [{"type": "text", "text": text}]}}]}
        api.body = json.dumps(body, ensure_ascii=False).encode()

    reply("连接成功")
    result = session.handle({"type": "testAi"})
    assert result["ok"] and result["state"]["ai_test_message"] == "连接成功"
    assert "api-fixture" not in repr(result) and api.url not in repr(result)
    assert "内部主题" not in repr(api.requests[0])
    assert "保留原有分段和叙述顺序" not in repr(api.requests[0])
    reply('{"one_line_summary": "完成了本周工作。"}')
    proposed = session.handle({"type": "suggestPolish", "payload": {"section_key": "basic_info"}})
    assert proposed["state"]["report"]["one_line_summary"] == "整理完本星期的工作了"
    result = session.handle({"type": "applyPolish", "payload": {"keys": ["one_line_summary"]}})
    assert result["ok"] and result["state"]["report"]["one_line_summary"] == "完成了本周工作。"
    assert len(api.requests) == 2
    path, header, body = api.requests[1]
    assert path == BASE_PATH + (RESPONSES_PATH if responses else CHAT_PATH)
    assert header == "Bearer api-fixture"
    assert all(r[0] == path and r[1] == header and r[2]["model"] == MODEL for r in api.requests)
    if responses:
        assert set(body) == {"model", "input", "store"} and body["store"] is False
    else:
        assert set(body) == {"model", "messages"}
    assert "内部主题" not in repr(body)
    assert "整理完本星期的工作了" in repr(body)
    assert "保留原有分段和叙述顺序" in repr(body)
    assert polish_style.STYLES["技术汇报"] in repr(body)
    assert polish_style.LEVELS["轻度"] in repr(body)
    assert "保留原有分段和叙述顺序" not in repr(result)


def test_every_section_uses_the_same_endpoint_model_and_prompt_across_reports(tmp_path, api):
    session = ElectronBridgeSession(tmp_path)
    for report_id in ["01", "02"]:
        session.handle({"type": "createReport", "payload": {"report_id": report_id}})
        session.controller.report = WeeklyReport(
            report_id=report_id, topic="标题保留", one_line_summary="原总结", feeling="原感受",
            projects=[ProjectItem(issue="原结果", records=[RecordItem(change="原变化")])],
            achievements=["原成果"], todos=[TodoItem(text="原待办", done=True)],
        )
        for section, expected in [
            ("basic_info", {"one_line_summary": "原总结"}),
            ("feeling", {"feeling": "原感受"}),
            ("overview", {"achievements": ["原成果"]}),
            ("projects", {"projects": [{"id": 0, "issue": "原结果", "records": [{"id": 0, "change": "原变化"}]}]}),
            ("todos", {"todos": [{"id": 0, "text": "原待办"}]}),
        ]:
            polished = json.dumps(expected, ensure_ascii=False).replace("原", "新")
            api.body = json.dumps({"choices": [{"message": {"content": polished}}]}).encode()
            result = session.handle({"type": "suggestPolish", "payload": {"section_key": section, "project_index": 0}})
            assert result["ok"], result.get("error")
            keys = [item["key"] for item in result["state"]["suggestions"]]
            result = session.handle({"type": "applyPolish", "payload": {"keys": keys}})
            assert result["ok"], result.get("error")
            body = api.requests[-1][2]
            assert json.loads(body["messages"][1]["content"].split("输入 JSON：\n")[-1]) == expected
        assert session.controller.report.todos[0] == TodoItem(text="新待办", done=True)
        assert session.controller.report.projects[0].records[0].change == "新变化"
        assert session.controller.report.topic == "标题保留"
    assert len(api.requests) == 10
    assert {(path, key, body["model"]) for path, key, body in api.requests} == {
        (BASE_PATH + CHAT_PATH, "Bearer api-fixture", MODEL)
    }
    assert len({body["messages"][0]["content"] for _, _, body in api.requests}) == 1


def test_no_key_local_connection_never_sends_empty_bearer(api):
    api.body = b'{"choices":[{"message":{"content":"ok"}}]}'
    assert ai_client.chat(AIConfig(api.url, "", MODEL), []) == "ok"
    assert api.requests[0][1] is None


@pytest.mark.parametrize("code", [301, 302, 303, 307, 308, 400, 401, 403, 404, 413, 429, 500, 503])
def test_api_errors_do_not_leak_or_switch_endpoints(api, tmp_path, code):
    api.code = code
    api.body = b'{"error":{"message":"private-response api-fixture"}}'
    result = ElectronBridgeSession(tmp_path).handle({"type": "testAi"})
    assert len(api.requests) == 1
    assert not result["ok"] and "traceback" not in result["error"]
    assert "private-response" not in repr(result) and "api-fixture" not in repr(result)
    assert ("跳转" if code < 400 else f"HTTP {code}") in result["error"]["message"]


@pytest.mark.parametrize("data", [
    b"html error", b"\xff", b"null", b'{"choices":[]}', b'{"choices":[{"message":{"content":null}}]}',
    b'{"choices":[{"message":{"content":"  "}}]}',
    b'{"choices":[{"message":{"content":"api-fixture"}}]}',
    b'{"choices":[{"finish_reason":"length","message":{"content":"cut"}}]}',
    b'{"choices":[{"message":{"refusal":"no","content":"text"}}]}',
    b'{"error":{"message":"private-response"}}',
])
def test_invalid_success_body_is_not_reported_as_connected(api, data):
    api.body = data
    with pytest.raises(AIConfigError):
        ai_client.chat(AIConfig(api.url, "api-fixture", MODEL), [])
    assert len(api.requests) == 1


def test_responses_incomplete_or_refused_is_not_a_partial_success(api):
    config = AIConfig(api.url + "/responses", "api-fixture", MODEL)
    for obj in [
        {"status": "incomplete", "output_text": "cut"},
        {"output": [{"type": "message", "content": [{"type": "refusal", "refusal": "error"}]}]},
    ]:
        api.body = json.dumps(obj).encode()
        with pytest.raises(AIConfigError):
            ai_client.chat(config, [])


def test_timeout_has_safe_diagnostic(monkeypatch):
    def fail(*args, **kwargs):
        raise TimeoutError("private-fixture")

    monkeypatch.setattr(ai_client.HTTPSConnection, "request", fail)
    with pytest.raises(AIConfigError, match="超时") as exc:
        ai_client.chat(AIConfig("https://api.test" + BASE_PATH, "private-fixture", MODEL), [])
    assert "private-fixture" not in str(exc.value)
