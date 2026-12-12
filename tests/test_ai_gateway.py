from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import threading

import pytest

from WeekFlow.electron_bridge import ElectronBridgeSession
from WeekFlow.services import ai_gateway
from WeekFlow.services.ai_config import AIConfig, AIConfigError, CHAT_PATH, GATEWAY_PATH, RESPONSES_PATH


@pytest.fixture
def gateway(monkeypatch):
    """Real loopback HTTP, no upstream credentials and no report files."""
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            server.requests.append((self.path, self.headers["Authorization"], payload))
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
        url = f"http://127.0.0.1:{server.server_port}{GATEWAY_PATH}"
        server.url = url
        monkeypatch.setenv("WEEKFLOW_GATEWAY_URL", url)
        monkeypatch.setenv("WEEKFLOW_GATEWAY_KEY", "virtual-fixture")
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join(timeout=5)


@pytest.mark.parametrize("operation", ["", "/chat/completions", "/responses"])
def test_bridge_connection_and_polish_over_http(tmp_path, gateway, operation, monkeypatch):
    monkeypatch.setenv("WEEKFLOW_GATEWAY_URL", gateway.url + operation)
    session = ElectronBridgeSession(tmp_path)
    session.handle({"type": "createReport", "payload": {"topic": "内部主题", "report_id": "01"}})
    responses = operation == "/responses"

    def reply(text):
        if responses:
            body = {"status": "completed", "output": [
                {"type": "reasoning", "content": [{"text": "ignore"}]},
                {"type": "message", "content": [{"type": "output_text", "text": text}]},
            ]}
        else:
            body = {"choices": [{"message": {"content": [{"type": "text", "text": text}]}}]}
        gateway.body = json.dumps(body, ensure_ascii=False).encode()

    reply("连接成功")
    result = session.handle({"type": "testAi"})
    assert result["ok"] and result["state"]["ai_test_message"] == "连接成功"
    assert "virtual-fixture" not in repr(result) and gateway.url not in repr(result)
    assert "内部主题" not in repr(gateway.requests[0])
    reply('{"one_line_summary": "完成了本周工作。"}')
    result = session.handle({"type": "polish", "payload": {"section_key": "basic_info"}})
    assert result["ok"] and result["state"]["report"]["one_line_summary"] == "完成了本周工作。"
    assert len(gateway.requests) == 2
    path, header, body = gateway.requests[1]
    assert path == (RESPONSES_PATH if responses else CHAT_PATH)
    assert header == "Bearer virtual-fixture"
    assert set(body) == {"input" if responses else "messages", "store"}
    assert body["store"] is False
    assert "内部主题" in repr(body)


@pytest.mark.parametrize("code", [301, 302, 303, 307, 308, 400, 401, 403, 404, 413, 429, 500, 503])
def test_gateway_errors_do_not_leak_or_switch_endpoints(gateway, tmp_path, code):
    gateway.code = code
    gateway.body = b'{"error":{"message":"private-response virtual-fixture"}}'
    result = ElectronBridgeSession(tmp_path).handle({"type": "testAi"})
    assert len(gateway.requests) == 1
    assert not result["ok"] and "traceback" not in result["error"]
    assert "private-response" not in repr(result) and "virtual-fixture" not in repr(result)
    assert ("跳转" if code < 400 else f"HTTP {code}") in result["error"]["message"]


@pytest.mark.parametrize("data", [
    b"html error", b"\xff", b"null", b'{"choices":[]}', b'{"choices":[{"message":{"content":null}}]}',
    b'{"choices":[{"message":{"content":"  "}}]}',
    b'{"choices":[{"message":{"content":"virtual-fixture"}}]}',
    b'{"choices":[{"finish_reason":"length","message":{"content":"cut"}}]}',
    b'{"choices":[{"message":{"refusal":"no","content":"text"}}]}',
    b'{"error":{"message":"private-response"}}',
])
def test_invalid_success_body_is_not_reported_as_connected(gateway, data):
    gateway.body = data
    with pytest.raises(AIConfigError):
        ai_gateway.chat(AIConfig(gateway.url, "virtual-fixture"), [])
    assert len(gateway.requests) == 1


def test_responses_incomplete_or_refused_is_not_a_partial_success(gateway):
    config = AIConfig(gateway.url + "/responses", "virtual-fixture")
    for obj in [
        {"status": "incomplete", "output_text": "cut"},
        {"output": [{"type": "message", "content": [{"type": "refusal", "refusal": "error"}]}]},
    ]:
        gateway.body = json.dumps(obj).encode()
        with pytest.raises(AIConfigError):
            ai_gateway.chat(config, [])


def test_timeout_has_safe_diagnostic(monkeypatch):
    def fail(*args, **kwargs):
        raise TimeoutError("private-fixture")

    monkeypatch.setattr(ai_gateway.HTTPSConnection, "request", fail)
    with pytest.raises(AIConfigError, match="超时") as exc:
        ai_gateway.chat(AIConfig("https://gateway.test" + GATEWAY_PATH, "private-fixture"), [])
    assert "private-fixture" not in str(exc.value)
