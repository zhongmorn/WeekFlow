"""Export a report to editable Word or paginated PDF, entirely on this computer."""
from __future__ import annotations

import os
import re
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from PySide6.QtCore import QBuffer, QFile, QIODevice, QMarginsF, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QFont, QFontDatabase, QImage, QImageReader, QPageSize, QPainter,
    QPdfWriter, QTextLayout, QTextOption,
)
from PySide6.QtWidgets import QApplication

from WeekFlow.models.report import WeeklyReport
from WeekFlow.ui.theme import preferred_app_font_family

_ACCENTS = {"report": "2258B8", "spring": "096D94", "pink": "233E77"}
_INK = "142D4F"
_MUTED = "526781"
_PALE = "EFF5FC"
# Font size, bold, text color, space before and after (points).
_STYLES = {
    "meta": (10, True, "accent", 0, 4),
    "title": (21, True, _INK, 0, 6),
    "summary": (10.5, False, _INK, 2, 6),
    "section": (15, True, "accent", 11, 4),
    "project": (12, True, _INK, 6, 4),
    "body": (10.5, False, "293E57", 0, 4),
    "caption": (9, False, _MUTED, 1, 6),
}
_COLUMNS = ("日期", "时间", "名称", "内容", "结果")
_WIDTHS = (0.14, 0.10, 0.16, 0.31, 0.29)


def _clean(text: str) -> str:
    text = re.sub(r"<br\s*/?>", "\n", text.strip(), flags=re.IGNORECASE)
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", text)


def _read_image(directory: Path | None, relative: str) -> QImage | None:
    # Only allow regular raster images in this report's own figs folder.
    name = relative.replace("\\", "/")
    if not directory or not re.fullmatch(r"figs/[^/:\x00]+\.(?:png|jpg|jpeg|webp|bmp|gif)", name, re.I):
        return None
    try:
        if directory.anchor.startswith("\\\\"):
            return None
        root = directory.resolve(strict=True)
        path = root / name
        if path.parent.is_symlink() or path.parent.is_junction() or path.is_symlink():
            return None
        if path.resolve(strict=True).parent != root / "figs" or not path.is_file():
            return None
        reader = QImageReader(str(path), path.suffix[1:].lower().encode("ascii"))
        reader.setAutoDetectImageFormat(False)
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isEmpty() or size.width() * size.height() > 48_000_000:
            return None
        if max(size.width(), size.height()) > 2000:
            reader.setScaledSize(size.scaled(2000, 2000, Qt.AspectRatioMode.KeepAspectRatio))
        image = reader.read()
        return None if image.isNull() else image
    except (OSError, RuntimeError):
        return None


def _write_content(report: WeeklyReport, directory: Path | None, out: _Word | _Pdf) -> None:
    # Use only fields visible in the editor. Legacy settings and hidden fields stay local.
    meta = "   /   ".join(s for s in ("工作周报", _clean(report.report_id), _clean(report.cycle)) if s)
    out.text("meta", meta)
    if report.topic.strip():
        out.text("title", _clean(report.topic))
    if report.one_line_summary.strip():
        out.text("summary", _clean(report.one_line_summary))

    achievements = [_clean(item) for item in report.achievements if item.strip()]
    if achievements:
        out.text("section", "本周成果")
        for line in achievements:
            out.text("body", "•  " + line)

    has_projects = False
    for index, project in enumerate(report.projects, 1):
        rows = []
        for item in project.records:
            row = tuple(_clean(v) for v in (*item.normalized_date_time(), item.name, item.change, item.result))
            if any(row):
                rows.append(row)
        fields = [("本周推进", project.summary), ("下一步", project.next_step), ("结果说明", project.issue)]
        if not (project.name.strip() or rows or project.result_images or any(v.strip() for _, v in fields)):
            continue
        if not has_projects:
            out.text("section", "项目进展")
            has_projects = True
        out.text("project", _clean(project.name) or f"项目 {index}")
        for label, value in fields:
            if value.strip():
                out.text("body", f"{label.ljust(4, '　')}　{_clean(value)}")
        if rows:
            out.table(rows)
        for number, path in enumerate(project.result_images, 1):
            image = _read_image(directory, path)
            if image is not None:
                scale = min(0.75, 445 / image.width(), 240 / image.height())
                out.picture(image, image.width() * scale, image.height() * scale)
            out.text("caption", f"结果图 {number}" + ("（图片不可用）" if image is None else ""))

    todos = [item for item in report.todos if item.text.strip()]
    if todos:
        out.text("section", "待跟进事项")
        for item in todos:
            out.text("body", ("已完成　" if item.done else "待跟进　") + _clean(item.text))
    if report.feeling.strip():
        out.text("section", "本周感受")
        out.text("body", _clean(report.feeling))


def _xml(tag: str, **attributes):
    element = OxmlElement("w:" + tag)
    for key, value in attributes.items():
        element.set(qn("w:" + key), value)
    return element


class _Word:
    def __init__(self, accent: str):
        self.accent = accent
        self.doc = Document()
        self.doc.core_properties.author = ""
        self.doc.core_properties.comments = ""
        section = self.doc.sections[0]
        section.page_width, section.page_height = Mm(210), Mm(297)
        section.left_margin = section.right_margin = Mm(20)
        section.top_margin = section.bottom_margin = Mm(18)
        footer = section.footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        self._run(footer, "工作周报     /     ", 9, False, _MUTED)
        footer._p.append(_xml("fldSimple", instr="PAGE"))

    @staticmethod
    def _run(p, text, size, bold, color):
        run = p.add_run(text)
        run.font.name = "Microsoft YaHei"
        run._r.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        run.font.size = Pt(size)
        run.bold = bold
        run.font.color.rgb = RGBColor.from_string(color)

    def text(self, kind, value):
        size, bold, color, before, after = _STYLES[kind]
        style = {"section": "Heading 1", "project": "Heading 2"}.get(kind, "Normal")
        p = self.doc.add_paragraph(style=style)
        fmt = p.paragraph_format
        fmt.space_before, fmt.space_after, fmt.line_spacing = Pt(before), Pt(after), 1.25
        fmt.keep_with_next = kind in ("meta", "title", "section", "project")
        fmt.widow_control = True
        if kind == "summary":
            p._p.get_or_add_pPr().append(_xml("shd", fill=_PALE))
            fmt.left_indent, fmt.right_indent = Pt(7), Pt(7)
        if kind == "caption":
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        self._run(p, value, size, bold, self.accent if color == "accent" else color)

    def table(self, rows):
        table = self.doc.add_table(rows=0, cols=len(_WIDTHS))
        table.autofit = False
        for column, width in zip(table.columns, _WIDTHS):
            column.width = Mm(170 * width)
        for index, values in enumerate([_COLUMNS, *rows]):
            row = table.add_row()
            if index == 0:
                row._tr.get_or_add_trPr().append(_xml("tblHeader", val="true"))
            fill = self.accent if index == 0 else (_PALE if index % 2 else "F8FAFD")
            for cell, value in zip(row.cells, values):
                cell._tc.get_or_add_tcPr().append(_xml("shd", fill=fill))
                p = cell.paragraphs[0]
                fmt = p.paragraph_format
                fmt.space_before, fmt.space_after, fmt.line_spacing = Pt(4), Pt(4), 1.15
                fmt.keep_with_next = index == 0
                self._run(p, value, 9, index == 0, "FFFFFF" if index == 0 else _INK)

    def picture(self, image, width, height):
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not image.save(buffer, "PNG"):
            raise OSError("无法转换结果图片。")
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(1)
        p.add_run().add_picture(BytesIO(bytes(buffer.data())), width=Pt(width), height=Pt(height))


class _Pdf:
    """Lay out searchable text in half-point units and split long rows at line boundaries."""

    def __init__(self, writer: QPdfWriter, painter: QPainter, accent: str):
        self.writer, self.painter, self.accent = writer, painter, accent
        self.family = preferred_app_font_family(QFontDatabase.families())
        self.width = writer.width()
        self.bottom = writer.height() - 58
        self.page = 0
        self._new_page()

    def _font(self, size, bold=False):
        font = QFont(self.family)
        font.setPixelSize(round(size * 2))
        font.setBold(bold)
        return font

    def _new_page(self):
        if self.page and not self.writer.newPage():
            raise OSError("PDF 分页失败。")
        self.page += 1
        self.y = 0
        p = self.painter
        p.fillRect(0, self.bottom + 20, self.width, 2, QColor("#DBE4F0"))
        p.setFont(self._font(9))
        p.setPen(QColor("#" + _MUTED))
        p.drawText(0, self.bottom + 49, "工作周报")
        p.drawText(QRectF(0, self.bottom + 24, self.width, 36),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, str(self.page))

    def _layout(self, text, font, width):
        layout = QTextLayout(text.replace("\n", "\u2028"), font, self.writer)
        opt = QTextOption()
        opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        layout.setTextOption(opt)
        layout.beginLayout()
        while (line := layout.createLine()).isValid():
            line.setLineWidth(width)
        layout.endLayout()
        return layout

    def text(self, kind, value):
        size, bold, color, before, after = _STYLES[kind]
        color = self.accent if color == "accent" else color
        inset = 18 if kind == "summary" else 0
        line_height = int(size * 3.15)
        layout = self._layout(value, self._font(size, bold), self.width - inset * 2)
        keep = {"section": 220 if value == "项目进展" else 110, "project": 156, "meta": 60}.get(kind, 0)
        if self.y and self.y + 2 * before + line_height + keep > self.bottom:
            self._new_page()
        if self.y:
            self.y += 2 * before
        for i in range(layout.lineCount()):
            if self.y + line_height > self.bottom:
                self._new_page()
            if inset:
                self.painter.fillRect(0, self.y, self.width, line_height, QColor("#" + _PALE))
                self.painter.fillRect(0, self.y, 5, line_height, QColor("#" + self.accent))
            self.painter.setPen(QColor("#" + color))
            line = layout.lineAt(i)
            x = (self.width - line.naturalTextWidth()) / 2 if kind == "caption" else inset
            line.draw(self.painter, QPointF(x, self.y + (line_height - line.height()) / 2))
            self.y += line_height
        self.y += 2 * after

    def table(self, rows):
        widths = [round(self.width * value) for value in _WIDTHS]
        widths[-1] += self.width - sum(widths)

        def header():
            self.painter.fillRect(0, self.y, self.width, 42, QColor("#" + self.accent))
            self.painter.setFont(self._font(9, True))
            self.painter.setPen(QColor("#FFFFFF"))
            x = 10
            for title, width in zip(_COLUMNS, widths):
                self.painter.drawText(x, self.y + 28, title)
                x += width
            self.y += 42

        self.y += 5
        for index, row in enumerate(rows):
            cells = [self._layout(value, self._font(9), width - 20) for value, width in zip(row, widths)]
            lines = max(c.lineCount() for c in cells)
            fits_fresh_page = lines * 27 + 58 <= self.bottom
            if index == 0:
                # Keep the header with the first row or the start of a multi-page row.
                minimum_lines = lines if fits_fresh_page else 2
                if self.y + 58 + minimum_lines * 27 > self.bottom:
                    self._new_page()
                header()
            first = 0
            while first < lines:
                capacity = (self.bottom - self.y - 16) // 27
                if capacity < 1 or (first == 0 and capacity < lines and fits_fresh_page):
                    self._new_page()
                    header()
                    capacity = (self.bottom - self.y - 16) // 27
                end = min(first + capacity, lines)
                height = 16 + (end - first) * 27
                self.painter.fillRect(0, self.y, self.width, height, QColor("#F8FAFD" if index % 2 else "#" + _PALE))
                self.painter.setPen(QColor("#" + _INK))
                x = 10
                for cell, width in zip(cells, widths):
                    for line in range(first, min(cell.lineCount(), end)):
                        cell.lineAt(line).draw(self.painter, QPointF(x, self.y + 8 + (line - first) * 27))
                    x += width
                self.y += height
                first = end
        self.y += 8

    def picture(self, image, width, height):
        if self.y + height * 2 + 52 > self.bottom:
            self._new_page()
        self.painter.drawImage(QRectF(self.width / 2 - width, self.y + 10, width * 2, height * 2), image)
        self.y += int(height * 2 + 12)


def _save_pdf(report: WeeklyReport, directory: Path | None, output: Path, accent: str):
    if QApplication.instance() is None:
        QApplication([])
    if not QFontDatabase.families() and os.name == "nt":
        # Qt's offscreen backend does not enumerate the installed Windows fonts.
        fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        for name in ("msyh.ttc", "msyhbd.ttc", "simsun.ttc", "segoeui.ttf"):
            QFontDatabase.addApplicationFont(str(fonts / name))
    device = QFile(str(output))
    if not device.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError("无法写入 PDF 文件。")
    try:
        writer = QPdfWriter(device)
        writer.setResolution(144)
        writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        writer.setPageMargins(QMarginsF(20, 17, 20, 14))
        writer.setTitle(report.topic or report.report_id)
        painter = QPainter(writer)
        if not painter.isActive():
            raise OSError("无法创建 PDF 文件。")
        try:
            _write_content(report, directory, _Pdf(writer, painter, accent))
        finally:
            painter.end()
        if not device.flush() or device.error() != QFile.FileError.NoError:
            raise OSError("写入 PDF 文件失败，请检查磁盘空间。")
    finally:
        device.close()


def export_report(report: WeeklyReport, directory: Path | None, output: Path) -> Path:
    """Write a complete export next to the destination and replace it only on success."""
    output = Path(output)
    suffix = output.suffix.lower()
    if suffix not in {".docx", ".pdf"}:
        raise ValueError("请选择 .docx 或 .pdf 文件。")
    accent = _ACCENTS.get(report.preview_theme, _ACCENTS["report"])
    with NamedTemporaryFile(dir=output.parent, suffix=suffix, delete=False) as temporary:
        path = Path(temporary.name)
    try:
        if suffix == ".docx":
            word = _Word(accent)
            word.doc.core_properties.title = _clean(report.topic or report.report_id)[:255]
            _write_content(report, directory, word)
            word.doc.save(path)
        else:
            _save_pdf(report, directory, path, accent)
        path.replace(output)
    finally:
        path.unlink(missing_ok=True)
    return output
