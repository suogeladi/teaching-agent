"""从上传的课程资料和成绩表中提取纯文本，仅作为数据读取。"""
from __future__ import annotations

import csv
import io
from pathlib import Path

from runtime_errors import UserError

MAX_TEXT = 200_000


def _clip(parts: list[str], limit: int = MAX_TEXT) -> str:
    text = "\n".join(part.strip() for part in parts if part and part.strip())
    if len(text) > limit:
        text = text[:limit] + "\n…（以下内容已截断）"
    return text


def extract_text(path: Path, ext: str | None = None) -> str:
    target = Path(path)
    suffix = (ext or target.suffix).lower().lstrip(".")
    try:
        if suffix == "pdf":
            from pypdf import PdfReader

            reader = PdfReader(target)
            pages = [page.extract_text() or "" for page in reader.pages[:80]]
            return _clip(pages)
        if suffix == "docx":
            from docx import Document

            doc = Document(target)
            parts = [p.text for p in doc.paragraphs]
            for table in doc.tables:
                parts.extend(" | ".join(cell.text for cell in row.cells) for row in table.rows)
            return _clip(parts)
        if suffix == "pptx":
            from pptx import Presentation

            deck = Presentation(target)
            parts = []
            for index, slide in enumerate(deck.slides, 1):
                parts.append(f"[第 {index} 页]")
                for shape in slide.shapes:
                    if getattr(shape, "has_text_frame", False):
                        parts.append(shape.text_frame.text)
                    if getattr(shape, "has_table", False):
                        for row in shape.table.rows:
                            parts.append(" | ".join(cell.text for cell in row.cells))
            return _clip(parts)
        if suffix == "xlsx":
            from openpyxl import load_workbook

            workbook = load_workbook(target, read_only=True, data_only=True)
            try:
                parts = []
                for sheet in workbook.worksheets[:10]:
                    parts.append(f"[工作表：{sheet.title}]")
                    for index, row in enumerate(sheet.iter_rows(values_only=True), 1):
                        if index > 1000:
                            parts.append("…（行数已截断）")
                            break
                        values = [str(value) for value in row if value is not None]
                        if values:
                            parts.append(" | ".join(values))
                return _clip(parts)
            finally:
                workbook.close()
        if suffix in {"txt", "md"}:
            return target.read_text(encoding="utf-8-sig", errors="replace")[:MAX_TEXT]
        if suffix == "csv":
            raw = target.read_text(encoding="utf-8-sig", errors="replace")
            rows = []
            for index, row in enumerate(csv.reader(io.StringIO(raw))):
                if index > 1000:
                    rows.append("…（行数已截断）")
                    break
                rows.append(" | ".join(row))
            return _clip(rows)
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
