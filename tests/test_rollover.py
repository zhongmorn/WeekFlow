import shutil
from copy import deepcopy
from datetime import date

import pytest

from WeekFlow.models.report import ProjectItem, RecordItem, TodoItem, WeeklyReport
from WeekFlow.services.rollover import build_next_report, week_defaults


def _source():
    return WeeklyReport(
        report_id="2649", topic="活动筹备", cycle="上周", preview_theme="spring",
        one_line_summary="上周总结", achievements=["上周成果"], feeling="充实",
        projects=[
            ProjectItem(
                name="宣传", summary="进展", issue="结果", next_step="发布公告",
                result_images=["figs/现场.png"], records=[RecordItem(change="旧记录")],
            ),
            ProjectItem(name="物资", next_step="核对数量"),
            ProjectItem(),
        ],
        todos=[
            TodoItem(done=True, text="已完成"), TodoItem(text="未完成"),
            TodoItem(text="未完成 "), TodoItem(text="宣传：发布公告"), TodoItem(),
        ],
    )


def _build(tmp_path, report, **options):
    return build_next_report(
        source=report, report_id="2650", cycle="本周", topic="", options=options,
        source_dir=tmp_path / "old", dest_dir=tmp_path / "new",
    )


def test_iso_week_defaults_cover_sunday_and_year_boundary():
    assert week_defaults(date(2026, 12, 13)) == {
        "report_id": "2650", "cycle": "2026.12.07 - 2026.12.13", "stem": "2026-W50",
    }
    expected = {"report_id": "2053", "cycle": "2020.12.28 - 2021.01.03", "stem": "2020-W53"}
    assert week_defaults(date(2021, 1, 1)) == expected
    assert week_defaults(date(2020, 12, 28)) == expected
    assert week_defaults() == week_defaults(date.today())


def test_defaults_copy_only_names_open_todos_and_project_plans(tmp_path):
    source = _source()
    before = deepcopy(source)
    report = _build(tmp_path, source)
    assert report.report_id == "2650" and report.cycle == "本周"
    assert report.topic == source.topic and report.preview_theme == "spring"
    assert report.projects == [ProjectItem(name="宣传"), ProjectItem(name="物资")]
    assert report.todos == [TodoItem(text=t) for t in ["未完成", "宣传：发布公告", "物资：核对数量"]]
    assert not report.one_line_summary and not report.achievements and not report.feeling
    report.projects[0].name = "修改名字"
    report.todos[0].done = True
    assert source == before
    assert not (tmp_path / "new").exists()


def test_options_are_independent(tmp_path):
    source = _source()
    result = _build(tmp_path, source, projects=False, todos=False, feeling=True)
    assert result.projects == [ProjectItem()]
    assert result.todos == [TodoItem(text="宣传：发布公告"), TodoItem(text="物资：核对数量")]
    assert result.feeling == source.feeling
    result = _build(tmp_path, source, plans=False)
    assert [t.text for t in result.todos] == ["未完成", "宣传：发布公告"]
    assert not _build(tmp_path, source, plans=False, todos=False).todos


def test_opt_in_images_are_local_deduplicated_and_never_overwrite(tmp_path):
    source = _source()
    older = tmp_path / "old/figs"
    newer = tmp_path / "new/figs"
    older.mkdir(parents=True)
    newer.mkdir(parents=True)
    (older / "现场.png").write_bytes(b"source")
    (newer / "现场.png").write_bytes(b"existing")
    (older / "ignored.txt").write_bytes(b"ignored")
    (tmp_path / "old/outside.png").write_bytes(b"outside")
    source.projects[0].result_images.extend([
        "figs/missing.png", "figs/../outside.png", "figs/..\\outside.png", "outside.png",
        "figs/ignored.txt", str(older / "现场.png"), "https://example.test/image.jpg", "figs/现场.png",
        "figs/C:现场.png", "figs/NUL.png",
    ])
    source.projects[1].result_images = ["figs\\现场.png"]
    before = deepcopy(source)
    report = _build(tmp_path, source, images=True)
    assert all(p.result_images == ["figs/现场-2.png"] for p in report.projects)
    assert (older / "现场.png").read_bytes() == b"source"
    assert (newer / "现场.png").read_bytes() == b"existing"
    assert (newer / "现场-2.png").read_bytes() == b"source"
    assert len(list(newer.iterdir())) == 2
    assert source == before


@pytest.mark.parametrize("existing", [True, False])
def test_failed_image_copy_removes_only_images_created_by_this_attempt(tmp_path, monkeypatch, existing):
    source = _source()
    source.projects[0].result_images = ["figs/a.png", "figs/b.png"]
    older = tmp_path / "old/figs"
    newer = tmp_path / "new/figs"
    older.mkdir(parents=True)
    if existing:
        newer.mkdir(parents=True)
        (newer / "a.png").write_bytes(b"existing")
    (older / "a.png").write_bytes(b"source")
    (older / "b.png").write_bytes(b"incomplete")
    copy = shutil.copyfileobj

    def fail_second(src, dest):
        copy(src, dest)
        if src.name.endswith("b.png"):
            raise OSError("disk full")

    monkeypatch.setattr(shutil, "copyfileobj", fail_second)
    with pytest.raises(OSError):
        _build(tmp_path, source, images=True)
    if existing:
        assert [path.name for path in newer.iterdir()] == ["a.png"]
        assert (newer / "a.png").read_bytes() == b"existing"
    else:
        assert not newer.parent.exists()


def test_same_directory_or_invalid_option_cannot_modify_original(tmp_path):
    with pytest.raises(ValueError):
        build_next_report(_source(), "2650", "新主题", "", {}, tmp_path, tmp_path)
    with pytest.raises(ValueError):
        _build(tmp_path, _source(), images="false")
    assert not list(tmp_path.iterdir())
