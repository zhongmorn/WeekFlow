from __future__ import annotations

import os
import sys
from uuid import uuid4

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLineEdit

from WeekFlow.services import ai_config, ai_settings
from WeekFlow.services.ai_config import AIConfig, AIConfigError, ai_status, load_ai_config, save_ai_config


BASE = "https://gateway.example.test/openai_passthrough/v1"


@pytest.fixture(autouse=True)
def isolated_config(monkeypatch):
    monkeypatch.delenv("WEEKFLOW_GATEWAY_KEY", raising=False)
    monkeypatch.delenv("WEEKFLOW_GATEWAY_URL", raising=False)
    monkeypatch.setattr(ai_config, "_CREDENTIAL", f"WeekFlow/test-{uuid4().hex}")


@pytest.mark.parametrize("suffix", ["", "/chat/completions", "/responses"])
def test_gateway_paths_are_explicit(suffix):
    config = AIConfig(f"  {BASE}{suffix}/  ", " mock-virtual-key ")
    assert config.endpoint == BASE + (suffix or "/chat/completions")
    assert config.api_key == "mock-virtual-key"
    assert config.api_key not in repr(config)


@pytest.mark.parametrize("url", [
    "", "https://provider.example/v1", "https://example.test/console",
    "http://example.test/openai_passthrough/v1",
    "https://{host}/openai_passthrough/v1",
    "https://user@example.test/openai_passthrough/v1",
    "https://example.test:70000/openai_passthrough/v1",
    "https://example.test:0/openai_passthrough/v1",
    "https://[bad-host/openai_passthrough/v1",
    "file:///openai_passthrough/v1",
    BASE + "/images/generations", BASE + "/../models", BASE + "/responses/chat/completions",
    BASE + "?key=private", BASE + "#fragment", BASE + "\n/test",
])
def test_rejects_non_gateway_addresses_and_arbitrary_operations(url):
    with pytest.raises(AIConfigError) as exc:
        AIConfig(url, "mock-key")
    assert "private" not in str(exc.value)


@pytest.mark.parametrize("key", ["", "  ", "value\nHeader: xx", "Bearer fake", "a" * 513])
def test_invalid_key_is_rejected(key):
    with pytest.raises(AIConfigError):
        AIConfig(BASE, key)


def test_environment_is_an_independent_pair_and_never_exported(monkeypatch):
    def fail():
        pytest.fail("Do not read a saved key with an environment URL")

    monkeypatch.setattr(ai_config, "_credential_store", fail)
    monkeypatch.setenv("WEEKFLOW_GATEWAY_URL", BASE)
    assert not ai_status()["configured"]
    with pytest.raises(AIConfigError):
        load_ai_config()
    monkeypatch.setenv("WEEKFLOW_GATEWAY_KEY", "private-fixture")
    assert load_ai_config() == AIConfig(BASE, "private-fixture")
    status = ai_status()
    assert status["configured"]
    assert "private-fixture" not in repr(status) and BASE not in repr(status)
    with pytest.raises(AIConfigError):
        save_ai_config(None)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows credentials")
def test_windows_user_store_round_trip():
    pytest.importorskip("win32cred")
    config = AIConfig(BASE, "test-only-value")
    assert not ai_status()["configured"]
    try:
        save_ai_config(config)
        assert load_ai_config() == config
        assert ai_status()["configured"]
    finally:
        save_ai_config(None)
    assert not ai_status()["configured"]


def test_editing_gateway_clears_key_and_saving_uses_new_pair(monkeypatch):
    monkeypatch.setattr(ai_settings, "load_ai_config", lambda: AIConfig(BASE, "old-fixture"))
    saved = []
    monkeypatch.setattr(ai_settings, "save_ai_config", saved.append)
    app = QApplication.instance() or QApplication([])
    dialog = ai_settings.GatewayDialog()
    assert dialog.key.echoMode() == QLineEdit.EchoMode.Password
    assert dialog.key.text() == "old-fixture"
    dialog.url.setText(BASE + "/responses")
    assert dialog.key.text() == ""
    dialog.key.setText("new-fixture")
    dialog._save()
    assert saved == [AIConfig(BASE + "/responses", "new-fixture")]
    dialog.close()
