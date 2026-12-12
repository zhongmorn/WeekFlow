import json
from datetime import datetime
from pathlib import Path

import pytest

from WeekFlow.models.report import ProjectItem, TodoItem, WeeklyReport
from WeekFlow.services import report_history
from WeekFlow.services.report_history import ReportHistory


def test_draft_restart_independent_from_saved_report_and_other_drafts(tmp_path):
    first = ReportHistory(tmp_path, "第01周")
    second = ReportHistory(tmp_path, "第02周")
    assert first.read_draft() is None
    assert first.entries() == []
    assert not (tmp_path / "data").exists()
    first.write_draft(WeeklyReport(report_id="01", topic="初稿"))
    second.write_draft(WeeklyReport(report_id="02", topic="另一份"))
    draft = WeeklyReport(
        report_id="01",
        topic="最新修改",
        projects=[ProjectItem(name="项目", result_images=["figs/example.png"])],
        todos=[TodoItem(done=True, text="事项")],
    )
    first.write_draft(draft)
    assert ReportHistory(tmp_path, "第01周").read_draft() == draft
    assert first.entries() == []
    # The library should not discover drafts or snapshots as extra reports.
    first.snapshot(draft, "手动保存")
    assert not list((tmp_path / "data").glob("*/*.json"))
    first.clear_draft()
    first.clear_draft()
    assert first.read_draft() is None
    assert second.read_draft().topic == "另一份"
    assert first.load(first.entries()[0]["id"]) == draft


def test_history_deduplicates_and_restores_a_fresh_copy(tmp_path):
    history = ReportHistory(tmp_path, "first")
    original = WeeklyReport.from_dict({
        "report_id": "01", "topic": "工作", "ai": {"config": {"api_key": "legacy-value"}},
    })
    history.snapshot(original, "手动保存")
    history.snapshot(original, "AI 润色前")
    history.snapshot(original, "上次保存")
    assert len(history.entries()) == 1
    older = history.entries()[0]
    datetime.fromisoformat(older["time"])
    assert older["label"] == "AI 润色前"
    original.topic = "整理工作"
    history.snapshot(original, "恢复前")
    assert [entry["label"] for entry in history.entries()] == ["恢复前", "AI 润色前"]
    restored = history.load(older["id"])
    assert restored.topic == "工作"
    restored.topic = "不应修改历史"
    assert history.load(older["id"]).topic == "工作"
    for version in (tmp_path / "data/first/.history").glob("*.json"):
        assert "legacy-value" not in version.read_text(encoding="utf-8")


def test_history_rotation_preserves_draft_and_unrelated_files(tmp_path, monkeypatch):
    monkeypatch.setattr(report_history, "MAX_SNAPSHOTS", 3)
    monkeypatch.setattr(report_history.time, "time_ns", lambda: 1000)
    history = ReportHistory(tmp_path, "2026-W50")
    history.write_draft(WeeklyReport(report_id="2650", topic="草稿"))
    other = tmp_path / "data/2026-W50/.history/other.json"
    other.write_text("{}", encoding="utf-8")
    for i in range(6):
        history.snapshot(WeeklyReport(report_id="2650", topic=str(i)), "手动保存")
    assert [history.load(item["id"]).topic for item in history.entries()] == ["5", "4", "3"]
    assert history.read_draft().topic == "草稿"
    assert other.exists()


def test_corrupt_or_foreign_entries_are_not_restored(tmp_path):
    history = ReportHistory(tmp_path, "one")
    original = WeeklyReport(report_id="01", topic="原文")
    history.write_draft(original)
    history.snapshot(original, "手动保存")
    entry_id = history.entries()[0]["id"]
    directory = tmp_path / "data/one/.history"
    path = directory / f"{entry_id}.json"
    data = json.loads(path.read_bytes())
    data["stem"] = "another"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert history.entries() == []
    with pytest.raises(ValueError):
        history.load(entry_id)
    for broken in (b"bad json", b"null", b"{}", b'{"stem":"one","report":{}}'):
        (directory / "draft.json").write_bytes(broken)
        assert history.read_draft() is None


@pytest.mark.parametrize("stem", ["", ".", "..", "../other", "..\\other", "c:other", "a/b", "NUL", "bad."])
def test_invalid_stem_is_rejected(tmp_path, stem):
    with pytest.raises(ValueError):
        ReportHistory(tmp_path, stem)


@pytest.mark.parametrize("entry_id", ["draft", "../another", "a/b", "C:\\bad", "0" * 20 + ".json", None])
def test_invalid_version_id_is_rejected(tmp_path, entry_id):
    with pytest.raises(ValueError):
        ReportHistory(tmp_path, "safe").load(entry_id)


def test_failed_atomic_replace_keeps_previous_draft(tmp_path, monkeypatch):
    history = ReportHistory(tmp_path, "one")
    previous = WeeklyReport(report_id="01", topic="旧草稿")
    history.write_draft(previous)

    def fail(*args, **kwargs):
        raise PermissionError("locked")

    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(PermissionError):
        history.write_draft(WeeklyReport(report_id="01", topic="新草稿"))
    assert history.read_draft() == previous
    assert [p.name for p in (tmp_path / "data/one/.history").iterdir()] == ["draft.json"]


def test_linked_history_directory_cannot_escape(tmp_path, monkeypatch):
    other = tmp_path / "elsewhere"
    other.mkdir()
    folder = tmp_path / "data/weekly"
    folder.mkdir(parents=True)
    # Simulate a junction on Windows machines without symlink privileges.
    resolve = Path.resolve
    monkeypatch.setattr(Path, "resolve", lambda path: other if path == folder / ".history" else resolve(path))
    with pytest.raises(ValueError):
        ReportHistory(tmp_path, "weekly").write_draft(WeeklyReport(report_id="01"))
    assert not list(other.iterdir())
