"""End-to-end bridge flows using temporary reports and a local fake AI."""

import base64
import json
import zipfile
from pathlib import Path

import pytest

from WeekFlow.electron_bridge import ElectronBridgeSession
from WeekFlow.services import storage
from WeekFlow.services.polish_style import AIConfigError, PolishStyle, load_style


SAMPLE_PNG = Path(__file__).resolve().parents[1] / "examples/data/demo-community/figs/demo-result-01.png"


class FakeAI:
    fail = False

    def polish_current_section(self, report, **kwargs):
        report.one_line_summary = "建议总结"
        report.feeling = "建议感受"
        report.projects[0].summary = "项目新进展"
        if self.fail:
            raise AIConfigError("请重试")


def command(session, name, **payload):
    response = session.handle({"type": name, "payload": payload})
    assert response["ok"], response.get("error")
    return response["state"]


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr("WeekFlow.electron_bridge.ai_status", lambda: {"configured": True})
    session = ElectronBridgeSession(tmp_path, ai_service=FakeAI())
    command(session, "createReport", stem="本周", topic="客户演示", persist=True)
    return session


def test_review_and_restore_saved_or_earlier_draft_after_restart(app, tmp_path):
    report = command(app, "listReports")["report"]
    report.update(one_line_summary="原总结", feeling="原感受")
    report["projects"][0].update(name="项目", summary="原进展")
    command(app, "replaceReport", report=report)
    path = Path(command(app, "saveCurrent")["current_json_path"])
    before = path.read_bytes()
    suggestions = command(app, "suggestPolish")
    assert not suggestions["has_draft"] and suggestions["report"] == report
    assert {s["key"] for s in suggestions["suggestions"]} == {"feeling", "one_line_summary", "project-0"}
    for keys in (None, [], ["topic"], ["project-1"], ["feeling", 1]):
        assert not app.handle({"type": "applyPolish", "payload": {"keys": keys}})["ok"]
    app.ai_service.fail = True
    assert not app.handle({"type": "suggestPolish"})["ok"]
    applied = command(app, "applyPolish", keys=["feeling", "project-0"])
    assert applied["has_draft"] and applied["is_dirty"]
    assert applied["report"]["one_line_summary"] == "原总结"
    assert applied["report"]["projects"][0]["summary"] == "项目新进展"
    assert applied["report"]["feeling"] == "建议感受"
    assert not app.handle({"type": "applyPolish", "payload": {"keys": ["feeling"]}})["ok"]

    restarted = ElectronBridgeSession(tmp_path)
    library = command(restarted, "listReports")["available_reports"]
    assert len(library) == 1 and library[0]["has_draft"]
    assert command(restarted, "openReport", path=path)["report"] == applied["report"]
    versions = command(restarted, "listHistory")["history"]
    assert versions[0]["id"] == "saved"
    assert any(entry["label"] == "AI 润色前" for entry in versions)
    viewed = command(restarted, "viewHistory", id="saved")
    assert "原感受" in viewed["history_markdown"] and viewed["report"] == applied["report"]
    assert command(restarted, "restoreHistory", id="saved")["report"] == report
    previous = command(restarted, "listHistory")["history"][1]
    assert previous["label"] == "恢复前"
    assert command(restarted, "restoreHistory", id=previous["id"])["report"] == applied["report"]
    assert path.read_bytes() == before
    assert not command(restarted, "saveCurrent")["has_draft"]
    assert json.loads(path.read_text(encoding="utf-8")) == applied["report"]


@pytest.mark.parametrize("action", ["discardPolish", "replaceReport", "openReport"])
def test_discard_edit_or_switch_invalidates_suggestions(app, action):
    state = command(app, "suggestPolish")
    command(app, action, report={**state["report"], "feeling": "手工修改"}, path=state["current_json_path"])
    assert not app.handle({"type": "applyPolish", "payload": {"keys": ["feeling"]}})["ok"]
    assert app.controller.report.feeling != "建议感受"


def test_paste_inherit_and_export_backup(app, tmp_path):
    initial = command(app, "listReports")
    original = Path(initial["current_json_path"])
    data_url = "data:image/png;base64," + base64.b64encode(SAMPLE_PNG.read_bytes()).decode()
    for invalid in ("", "data:image/png;base64,!!!!", "data:image/png;base64,AAAA", "file:///example.png"):
        assert not app.handle({"type": "pasteProjectImage", "payload": {"project_index": 0, "data_url": invalid}})["ok"]
    pasted = command(app, "pasteProjectImage", project_index=0, data_url=data_url)
    report = pasted["report"]
    relative = report["projects"][0]["result_images"][0]
    assert pasted["image_previews"][relative].startswith("data:image/jpeg;base64,")
    assert "data:image" not in str(report)
    report["projects"][0].update(name="试验", next_step="核对结果")
    report["todos"] = [{"text": "待办", "done": False}, {"text": "已办", "done": True}]
    command(app, "replaceReport", report=report)
    dest = tmp_path / "备份.zip"
    command(app, "exportDataBackup", path=dest)
    with zipfile.ZipFile(dest) as archive:
        assert "data/本周/.history/draft.json" in archive.namelist()
        assert "data/本周/" + relative in archive.namelist()
    created = command(app, "createReport", stem="下周", source_path=original, options={"images": True}, persist=True)
    assert created["report"]["cycle"] == created["week_defaults"]["cycle"]
    assert [todo["text"] for todo in created["report"]["todos"]] == ["待办", "试验：核对结果"]
    assert (Path(created["current_json_path"]).parent / relative).read_bytes() == (original.parent / relative).read_bytes()
    assert not app.handle({"type": "createReport", "payload": {"stem": "本周", "persist": True}})["ok"]
    assert app.controller.current_stem == "下周"
    assert command(app, "openReport", path=original)["report"] == report


def test_import_keeps_external_data_and_existing_same_name_report(app, tmp_path):
    external = tmp_path / "外部"
    (external / "figs").mkdir(parents=True)
    (external / "figs/图.png").write_bytes(SAMPLE_PNG.read_bytes())
    original = external / "本周.json"
    report = command(app, "listReports")["report"]
    report["projects"][0]["result_images"] = ["figs/图.png"]
    report["topic"] = "外部周报"
    original.write_text(json.dumps(report), encoding="utf-8")
    opened = command(app, "openReport", path=original)
    assert opened["current_stem"] == "本周-v2"
    report["feeling"] = "未保存的内容"
    changed = command(app, "replaceReport", report=report)
    assert Path(changed["current_json_path"]).exists()
    reopened = command(ElectronBridgeSession(tmp_path), "openReport", path=changed["current_json_path"])
    assert reopened["report"] == report and reopened["image_previews"]
    assert json.loads(original.read_text(encoding="utf-8"))["feeling"] == ""
    version = command(app, "saveAsNamed", stem="副本")
    assert version["image_previews"]
    assert command(app, "openReport", path=tmp_path / "data/本周/本周.json")["report"]["topic"] == "客户演示"


def test_failed_first_save_keeps_old_session_and_name_available(app, tmp_path, monkeypatch):
    with monkeypatch.context() as patch:
        def fail(*args):
            raise PermissionError("write failed")
        patch.setattr(storage, "_write_text", fail)
        assert not app.handle({"type": "createReport", "payload": {"stem": "下周", "persist": True}})["ok"]
    assert app.controller.current_stem == "本周"
    assert not (tmp_path / "data/下周").exists()
    created = command(app, "createReport", stem="下周", persist=True)
    assert not created["is_dirty"] and Path(created["current_json_path"]).is_file()


def test_checkpoint_and_failed_save_leave_draft_recoverable(app, tmp_path, monkeypatch):
    state = command(app, "listReports")
    path = Path(state["current_json_path"])
    original = path.read_bytes()
    command(app, "replaceReport", report={**state["report"], "one_line_summary": "写了一半"})
    monkeypatch.setattr("WeekFlow.electron_bridge.monotonic", lambda: app._last_snapshot + 301)
    command(app, "replaceReport", report={**state["report"], "one_line_summary": "写完了"})
    auto = command(app, "listHistory")["history"][1]
    assert "写了一半" in command(app, "viewHistory", id=auto["id"])["history_markdown"]
    replace = Path.replace

    def fail_if_report(self, target):
        if target == path:
            raise PermissionError("in use")
        return replace(self, target)

    monkeypatch.setattr(Path, "replace", fail_if_report)
    assert not app.handle({"type": "saveCurrent"})["ok"]
    assert path.read_bytes() == original
    reopened = command(ElectronBridgeSession(tmp_path), "openReport", path=path)
    assert reopened["report"]["one_line_summary"] == "写完了"


def test_failed_open_cannot_redirect_edits_to_another_report(app, tmp_path):
    report = command(app, "listReports")["report"]
    bad = tmp_path / "data" / "格式异常" / "格式异常.json"
    bad.parent.mkdir()
    original = json.dumps({**report, "feeling": None})
    bad.write_text(original, encoding="utf-8")
    assert not app.handle({"type": "openReport", "payload": {"path": bad}})["ok"]
    command(app, "replaceReport", report={**report, "topic": "新的标题"})
    assert command(app, "saveCurrent")["current_stem"] == "本周"
    assert bad.read_text(encoding="utf-8") == original
    assert not (bad.parent / ".history").exists()


def test_local_style_load_save_reset_and_invalid_settings(tmp_path, monkeypatch):
    path = tmp_path / "prefs" / "polish.json"
    monkeypatch.setattr("WeekFlow.services.polish_style._preferences_path", lambda: path)
    style = PolishStyle("学术科研", "深入", "保留单位")
    style.save()
    assert load_style() == style
    with pytest.raises(AIConfigError):
        PolishStyle(instruction="文" * 2001)
    assert load_style() == style
    path.write_bytes(b"invalid data")
    assert load_style() == PolishStyle()
    PolishStyle().save()
    assert not path.exists()
