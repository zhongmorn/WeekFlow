from __future__ import annotations

import os
import sys
from uuid import uuid4

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLineEdit

from WeekFlow.services import ai_config, ai_settings, polish_style
from WeekFlow.services.ai_config import AIConfig, AIConfigError, ai_status, load_ai_config, save_ai_config


BASE = "https://api.example.test/v1"
MODEL = "my-provider/model:latest"


@pytest.fixture(autouse=True)
def isolated_config(monkeypatch, tmp_path):
    monkeypatch.setattr(polish_style, "_preferences_path", lambda: tmp_path / "settings.json")
    for var in ai_config._ENV_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(ai_config, "_CREDENTIAL", f"WeekFlow/test-{uuid4().hex}")


@pytest.mark.parametrize("base,endpoint", [
    ("https://api.example.test", BASE + "/chat/completions"),
    (BASE + "/", BASE + "/chat/completions"),
    (BASE + "/chat/completions/", BASE + "/chat/completions"),
    (BASE + "/responses", BASE + "/responses"),
    ("https://api.test/api/v3", "https://api.test/api/v3/chat/completions"),
    ("https://api.test/compatible-mode/v1/", "https://api.test/compatible-mode/v1/chat/completions"),
    ("https://api.test:8080/custom/prefix", "https://api.test:8080/custom/prefix/chat/completions"),
])
def test_one_user_supplied_endpoint(base, endpoint):
    config = AIConfig(f"  {base}  ", " mock-key ", f"  {MODEL} ")
    assert config.endpoint == endpoint
    assert config.api_key == "mock-key" and config.model == MODEL
    assert config.api_key not in repr(config)


@pytest.mark.parametrize("url", [
    "", "http://example.test/v1", "https://example.test/console", "https://console.provider.example/v1",
    "https://{host}/v1", "https://user@example.test/v1", "https://example.test:70000/v1",
    "https://example.test:0/v1", "https://[bad-host/v1", "file:///v1", "http://localhost.example.test/v1",
    BASE + "/images/generations", BASE + "/../models", BASE + "/responses/chat/completions",
    BASE + "?key=private", BASE + "#fragment", BASE + "\n/test",
])
def test_rejects_unsafe_or_invalid_addresses(url):
    with pytest.raises(AIConfigError) as exc:
        AIConfig(url, "mock-key", MODEL)
    assert "private" not in str(exc.value)


@pytest.mark.parametrize("key", ["", "  ", "value\nHeader: xx", "Bearer fake", "a" * 513])
def test_invalid_key_is_rejected(key):
    with pytest.raises(AIConfigError, match="API Key"):
        AIConfig(BASE, key, MODEL)


@pytest.mark.parametrize("model", ["", "   ", "invalid\nmodel"])
def test_model_is_required(model):
    with pytest.raises(AIConfigError, match="模型"):
        AIConfig(BASE, "mock-key", model)


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "[::1]"])
def test_local_model_can_run_without_key(host):
    config = AIConfig(f"http://{host}:1234/v1", "", "local-model")
    assert config.endpoint == f"http://{host}:1234/v1/chat/completions"


def test_environment_never_combines_settings_or_exports_secrets(monkeypatch):
    def fail():
        pytest.fail("Do not read saved settings when an environment URL is configured")

    monkeypatch.setattr(ai_config, "_credential_store", fail)
    monkeypatch.setenv("WEEKFLOW_AI_BASE_URL", BASE)
    assert not ai_status()["configured"]
    with pytest.raises(AIConfigError):
        load_ai_config()
    monkeypatch.setenv("WEEKFLOW_AI_API_KEY", "private-fixture")
    assert not ai_status()["configured"]
    monkeypatch.setenv("WEEKFLOW_AI_MODEL", MODEL)
    assert load_ai_config() == AIConfig(BASE, "private-fixture", MODEL)
    status = ai_status()
    assert status["configured"]
    assert all(value not in repr(status) for value in (BASE, MODEL, "private-fixture"))
    with pytest.raises(AIConfigError):
        save_ai_config(None)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows credentials")
def test_windows_user_store_round_trip():
    pytest.importorskip("win32cred")
    config = AIConfig(BASE, "test-only-value", "模型名称-2026")
    assert not ai_status()["configured"]
    try:
        save_ai_config(config)
        assert load_ai_config() == config
        assert ai_status()["configured"]
    finally:
        save_ai_config(None)
    assert not ai_status()["configured"]


def test_editing_url_clears_key_and_saving_replaces_all_settings(monkeypatch):
    monkeypatch.setattr(ai_settings, "load_ai_config", lambda: AIConfig(BASE, "old-fixture", MODEL))
    saved = []
    monkeypatch.setattr(ai_settings, "save_ai_config", saved.append)
    app = QApplication.instance() or QApplication([])
    dialog = ai_settings.AISettingsDialog()
    assert dialog.key.echoMode() == QLineEdit.EchoMode.Password
    assert dialog.key.text() == "old-fixture" and dialog.model.text() == MODEL
    dialog.url.setText(BASE + "/responses")
    assert dialog.key.text() == ""
    dialog.key.setText("new-fixture")
    dialog.model.setText("new-model")
    dialog._save()
    assert saved == [AIConfig(BASE + "/responses", "new-fixture", "new-model")]
    dialog.close()
