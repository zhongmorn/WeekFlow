from __future__ import annotations

from copy import deepcopy
import os
from pathlib import Path
from zipfile import ZipFile

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from docx import Document
from PySide6.QtGui import QFontDatabase
from PySide6.QtPdf import QPdfDocument

from WeekFlow.models.report import ProjectItem, RecordItem, TodoItem, WeeklyReport
from WeekFlow.services import report_export
from WeekFlow.services.report_export import export_report


_DEMO = Path(__file__).resolve().parents[1] / "examples/data/demo-community/figs/demo-result-01.png"


@pytest.fixture
def report(tmp_path):
    (tmp_path / "figs").mkdir()
    (tmp_path / "figs" / "报告 图片.png").write_bytes(_DEMO.read_bytes())
    return WeeklyReport(
        report_id="Week 12", cycle="2026.03.16 - 2026.03.22", topic="测试研发周报",
        overview={"mainline": "unused-legacy-data"}, one_line_summary="测试小结",
        achievements=["成果 A & B", "", "发布试用版"],
        projects=[
            ProjectItem(
                name="项目A", summary="测试进展", next_step="下周计划", issue="第一段<br>第二段",
                result_images=["figs/报告 图片.png"],
                records=[RecordItem(time="260320-0930", name="验证", change="功能调整", result="通过")],
            ),
            ProjectItem(name="项目B", summary="第二项进度"),
            ProjectItem(),
        ],
        todos=[TodoItem(done=True, text="已处理"), TodoItem(text="待处理")], feeling="本周感受测试",
    )


def _pages(path):
    document = QPdfDocument(None)
    try:
        assert document.load(str(path)) == QPdfDocument.Error.None_
        return [document.getAllText(i).text() for i in range(document.pageCount())]
    finally:
        document.close()


def test_docx_has_native_content_table_status_and_local_picture(report, tmp_path):
    original = deepcopy(report)
    path = tmp_path / "周报.docx"
    assert export_report(report, tmp_path, path) == path
    assert report == original
    document = Document(path)
    content = "\n".join(p.text for p in document.paragraphs)
    for value in (
        "Week 12", report.cycle, report.topic, "测试小结", "成果 A & B", "发布试用版", "项目A",
        "测试进展", "下周计划", "第一段\n第二段", "第二项进度", "已完成　已处理", "待跟进　待处理", "本周感受测试",
    ):
        assert value in content
    assert "unused-legacy-data" not in content and "项目 3" not in content
    assert len(document.inline_shapes) == 1
    assert len(document.tables) == 1
    assert [c.text for c in document.tables[0].rows[1].cells] == ["260320", "0930", "验证", "功能调整", "通过"]
    with ZipFile(path) as package:
        assert package.testzip() is None
        xml = package.read("word/document.xml")
        assert b"tblHeader" in xml and b"eastAsia" in xml and b"figs/" not in xml


def test_images_outside_figs_never_reach_the_decoder(report, tmp_path, monkeypatch):
    outside = tmp_path / "outside.png"
    outside.write_bytes(_DEMO.read_bytes())
    project = report.projects[0]
    project.result_images = [
        "../outside.png", "figs/../outside.png", str(outside), r"figs\..\outside.png",
        "https://example.test/remote.png", "//server/remote.png", "figs/nested/test.png",
        "figs/test.svg", "figs/missing.png", "figs/test.png:other.png",
    ]
    monkeypatch.setattr(report_export, "QImageReader", lambda *args: pytest.fail("Unsafe or missing image read"))
    path = export_report(report, tmp_path, tmp_path / "out.docx")
    document = Document(path)
    content = "\n".join(p.text for p in document.paragraphs)
    assert not document.inline_shapes and "outside.png" not in content
    assert content.count("图片不可用") == len(project.result_images)


def test_invalid_picture_does_not_break_export(report, tmp_path):
    (tmp_path / "figs" / "报告 图片.png").write_bytes(b"invalid")
    path = export_report(report, tmp_path, tmp_path / "file.docx")
    assert not Document(path).inline_shapes
    assert report_export._read_image(None, "figs/报告 图片.png") is None


def test_pdf_contains_searchable_text_and_pictures(report, tmp_path):
    original = deepcopy(report)
    path = tmp_path / "周报.PDF"
    assert export_report(report, tmp_path, path) == path
    assert report == original
    assert b"/Image" in path.read_bytes()
    text = "".join("".join(page.split()) for page in _pages(path))
    for value in ("Week 12", report.cycle, "260320", "0930"):
        assert value.replace(" ", "") in text
    if "Microsoft YaHei" in QFontDatabase.families():
        for value in ("测试研发周报", "下周计划", "功能调整", "已处理", "待处理", "本周感受测试"):
            assert value in text
    assert "unused-legacy-data" not in text


def test_pdf_paginates_long_table_cells_and_free_text(report, tmp_path):
    project = report.projects[0]
    project.records = [RecordItem(name="First", change="words " * 1000 + "LASTCELL", result="result")]
    project.records.extend(RecordItem(name=f"Row{i}", change="data", result="value") for i in range(140))
    report.feeling = ("reflection\n" * 100) + "FINALTEXT"
    pages = _pages(export_report(report, tmp_path, tmp_path / "long.pdf"))
    assert len(pages) >= 6
    # PDFium may insert line breaks between individually positioned glyphs.
    pages = ["".join(page.split()) for page in pages]
    text = "".join(pages)
    assert text.count("words") == 1000
    assert "LASTCELL" in text and "Row139" in text
    assert text.count("reflection") == 100 and "FINALTEXT" in pages[-1]
    if "Microsoft YaHei" in QFontDatabase.families():
        assert sum("日期" in page and "结果" in page for page in pages) >= 3


def test_first_table_heading_stays_with_its_row(report, tmp_path, monkeypatch):
    monkeypatch.setattr(report_export, "_COLUMNS", ("Date", "Time", "Name", "Content", "Result"))
    project = report.projects[0]
    project.summary = "Step\n" * 17
    project.records = [RecordItem(name="First", change="Update\n" * 20)]
    pages = _pages(export_report(report, tmp_path, tmp_path / "header.pdf"))
    pages = ["".join(page.split()) for page in pages]
    assert len(pages) >= 2
    assert "Date" not in pages[0] and "Date" in pages[1] and "First" in pages[1]


@pytest.mark.parametrize("suffix", [".docx", ".pdf"])
def test_export_failure_retains_existing_file_and_removes_partial(monkeypatch, report, tmp_path, suffix):
    destination = tmp_path / ("existing" + suffix)
    destination.write_bytes(b"old")
    before = set(tmp_path.iterdir())

    def interrupt(*args):
        raise OSError("interrupted")

    monkeypatch.setattr(report_export, "_write_content", interrupt)
    with pytest.raises(OSError, match="interrupted"):
        export_report(report, tmp_path, destination)
    assert destination.read_bytes() == b"old"
    assert set(tmp_path.iterdir()) == before


def test_unsupported_format_is_rejected_before_writing(tmp_path):
    path = tmp_path / "report.json"
    with pytest.raises(ValueError, match="docx"):
        export_report(WeeklyReport(), None, path)
    assert not path.exists()
