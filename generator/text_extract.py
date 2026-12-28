"""从上传的课程资料和成绩表中提取纯文本，仅作为数据读取。"""
from __future__ import annotations

from collections.abc import Iterable
from io import StringIO
from pathlib import Path

from generator.ocr import image_text, pdf_pages
from runtime_errors import UserError

MAX_TEXT = 3_000_000
IMAGE_TYPES = {"png", "jpg", "jpeg"}


def _check_length(length: int) -> None:
    if length > MAX_TEXT:
        raise UserError("提取的正文超过 300 万字符，请拆分文件后再上传。")


def checked_text(text: str) -> str:
    _check_length(len(text))
    return text


def _join(parts: Iterable[str], *, paged=False) -> str:
    """边读边检查长度。保留空白页，使引用页码与阅读器一致。"""
    output = StringIO()
    for index, part in enumerate(parts):
        text = part.replace("\f", "\n").strip()
        if paged and index:
            output.write("\f")
        elif not paged and text and output.tell():
            output.write("\n")
        _check_length(output.tell() + len(text))
        output.write(text)
    return output.getvalue()


def _workbook_lines(workbook):
    for sheet in workbook.worksheets:
        yield f"[工作表：{sheet.title}]"
        sheet.reset_dimensions()  # 按实际行读取，避免为尾部空单元格填充数据。
        for row in sheet.iter_rows(values_only=True):
            yield " | ".join(str(value) for value in row if value is not None)


def extract_text(path: Path, ext: str | None = None) -> str:
    target = Path(path)
    suffix = (ext or target.suffix).lower().lstrip(".")
    try:
        if suffix in IMAGE_TYPES:
            return checked_text(image_text(target, suffix))
        if suffix == "pdf":
            return _join(pdf_pages(target), paged=True)
        if suffix == "docx":
            from docx import Document

            doc = Document(target)
            parts = [p.text for p in doc.paragraphs]
            for table in doc.tables:
                parts.extend(" | ".join(cell.text for cell in row.cells) for row in table.rows)
            return _join(parts)
        if suffix == "pptx":
            from pptx import Presentation

            deck = Presentation(target)
            parts = []
            for slide in deck.slides:
                lines = []
                for shape in slide.shapes:
                    if getattr(shape, "has_text_frame", False):
                        lines.append(shape.text_frame.text)
                    if getattr(shape, "has_table", False):
                        for row in shape.table.rows:
                            lines.append(" | ".join(cell.text for cell in row.cells))
                parts.append(_join(lines))
            return _join(parts, paged=True)
        if suffix == "xlsx":
            from openpyxl import load_workbook

            workbook = load_workbook(target, read_only=True, data_only=True)
            try:
                return _join(_workbook_lines(workbook))
            finally:
                workbook.close()
        if suffix in {"txt", "md", "csv"}:
            return checked_text(target.read_text(encoding="utf-8-sig"))
    except UnicodeError as exc:
        raise UserError("文本文件须为 UTF-8 编码。") from exc
    except Exception as exc:
        if isinstance(exc, UserError):
            raise
        raise UserError("无法读取该文件的文本内容，请检查文件是否损坏或加密。") from exc
    raise UserError(f"不支持的文件格式：{suffix or '未知'}。")


def extract_text_from_bytes(data: bytes, ext: str, folder: Path) -> str:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"extract-{id(data)}.{ext}"
    try:
        path.write_bytes(data)
        return extract_text(path, ext)
    finally:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
