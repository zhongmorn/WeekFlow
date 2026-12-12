"""Use one user-configured, OpenAI-compatible text endpoint for all reports."""
from __future__ import annotations

import json
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from ssl import SSLError
from urllib.parse import urlsplit

from WeekFlow.services.ai_config import AIConfig, AIConfigError, RESPONSES_PATH

_MAX_RESPONSE = 2 * 1024 * 1024
_INVALID = "AI 接口没有返回完整的文本，请检查模型和接口设置。"
_HTTP_HINTS = {
    400: "请检查模型名称与所填接口是否匹配。",
    401: "请检查 API Key 是否正确，是否与接口地址匹配。",
    403: "请确认 API Key 有权使用这个模型。",
    404: "未找到接口或模型，请核对地址和模型名称。",
    413: "周报内容过长，请缩短后重试。",
    429: "请求过于频繁，请稍后再试。",
    503: "AI 服务暂不可用，请稍后重试。",
}


def _post(config: AIConfig, payload: dict) -> dict:
    # A single POST. Do not follow redirects or retry against different hosts.
    url = urlsplit(config.endpoint)
    connection = HTTPSConnection if url.scheme == "https" else HTTPConnection
    client = connection(url.hostname, url.port, timeout=20)
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"
    try:
        client.request(
            "POST", url.path,
            body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
        )
        if client.sock is not None:
            client.sock.settimeout(60)
        with client.getresponse() as response:
            if response.status != 200:
                if 300 <= response.status < 400:
                    raise AIConfigError("接口要求跳转，已停止请求。请填写最终的 API 地址。")
                hint = _HTTP_HINTS.get(response.status, "请检查接口状态后重试。")
                raise AIConfigError(f"AI 请求失败（HTTP {response.status}）。{hint}")
            body = response.read(_MAX_RESPONSE + 1)
        if len(body) > _MAX_RESPONSE:
            raise AIConfigError("AI 回复过长，请缩短周报内容后重试。")
        data = json.loads(body.decode("utf-8-sig"))
    except TimeoutError:
        raise AIConfigError("AI 等待超时，请稍后重试。") from None
    except SSLError:
        raise AIConfigError("无法验证接口的 HTTPS 连接，请检查地址和证书。") from None
    except (OSError, HTTPException):
        raise AIConfigError("无法连接 AI 接口，请检查网络和接口地址。") from None
    except (ValueError, RecursionError):
        raise AIConfigError(_INVALID) from None
    finally:
        client.close()
    if not isinstance(data, dict) or data.get("error") is not None:
        raise AIConfigError(_INVALID)
    return data


def _text_parts(parts: list, kind: str) -> str:
    text = []
    for part in parts:
        if not isinstance(part, dict) or part.get("type", kind) != kind or not isinstance(part.get("text"), str):
            raise AIConfigError(_INVALID)
        text.append(part["text"])
    return "".join(text)


def _response_text(data: dict) -> str:
    if data.get("status", "completed") != "completed" or data.get("incomplete_details"):
        raise AIConfigError(_INVALID)
    if isinstance(data.get("output_text"), str):
        return data["output_text"]
    output = data.get("output")
    if not isinstance(output, list):
        raise AIConfigError(_INVALID)
    parts = []
    for item in output:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue  # reasoning items are not output
        if item.get("status", "completed") != "completed" or not isinstance(item.get("content"), list):
            raise AIConfigError(_INVALID)
        parts.append(_text_parts(item["content"], "output_text"))
    return "".join(parts)


def _chat_text(data: dict) -> str:
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise AIConfigError(_INVALID)
    message = choices[0].get("message")
    if choices[0].get("finish_reason", "stop") != "stop" or not isinstance(message, dict) or message.get("refusal"):
        raise AIConfigError(_INVALID)
    content = message.get("content")
    if isinstance(content, list):
        return _text_parts(content, "text")
    if not isinstance(content, str):
        raise AIConfigError(_INVALID)
    return content


def chat(config: AIConfig, messages: list[dict[str, str]]) -> str:
    if config.endpoint.endswith(RESPONSES_PATH):
        text = _response_text(_post(config, {"model": config.model, "input": messages, "store": False}))
    else:
        text = _chat_text(_post(config, {"model": config.model, "messages": messages}))
    if not text.strip() or (config.api_key and config.api_key in text):
        raise AIConfigError(_INVALID)
    return text.strip()
