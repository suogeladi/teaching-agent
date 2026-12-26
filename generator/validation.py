"""严格校验生成或上传文件的真实格式，拒绝仅修改扩展名的伪造文件。"""
from __future__ import annotations

import zipfile
from pathlib import Path

from runtime_errors import UserError


def _zip_has(path: Path, *names: str) -> bool:
    try:
        with zipfile.ZipFile(path) as archive:
            members = set(archive.namelist())
    except (OSError, zipfile.BadZipFile):
        return False
    return all(name in members for name in names)


def validate_docx(path: Path) -> dict:
    path = Path(path)
    if not path.is_file() or not _zip_has(path, "[Content_Types].xml", "word/document.xml"):
        raise UserError("输出文件不是有效的 Word 文档（DOCX）。")
    try:
        from docx import Document

        document = Document(path)
        paragraphs = sum(1 for p in document.paragraphs if p.text.strip())
        tables = len(document.tables)
        if paragraphs == 0 and tables == 0:
            raise UserError("Word 文档内容为空，已停止保存。")
    except UserError:
        raise
    except Exception as exc:
        raise UserError("Word 文档损坏或无法读取。") from exc
    return {"format": "docx", "valid": True, "paragraphs": paragraphs, "tables": tables}


def validate_pptx(path: Path) -> dict:
    path = Path(path)
    if not path.is_file() or not _zip_has(path, "[Content_Types].xml", "ppt/presentation.xml"):
        raise UserError("输出文件不是有效的 PowerPoint 演示文稿（PPTX）。")
    try:
        from pptx import Presentation

        deck = Presentation(path)
        slides = len(deck.slides)
        if slides < 1:
            raise UserError("PPT 没有幻灯片，已停止保存。")
        if not any(
            shape.has_text_frame and shape.text_frame.text.strip()
            for slide in deck.slides
            for shape in slide.shapes
        ):
            raise UserError("PPT 幻灯片缺少可编辑文字内容。")
    except UserError:
        raise
    except Exception as exc:
        raise UserError("PPT 文件损坏或无法读取。") from exc
    return {"format": "pptx", "valid": True, "slides": slides}


def validate_xlsx(path: Path) -> dict:
    path = Path(path)
    if not path.is_file() or not _zip_has(path, "[Content_Types].xml", "xl/workbook.xml"):
        raise UserError("输出文件不是有效的 Excel 工作簿（XLSX）。")
    workbook = None
    try:
        from openpyxl import load_workbook

        workbook = load_workbook(path, read_only=True, data_only=False)
        sheets = list(workbook.sheetnames)
        if not sheets:
            raise UserError("Excel 工作簿没有工作表，已停止保存。")
    except UserError:
        raise
    except Exception as exc:
        raise UserError("Excel 文件损坏或无法读取。") from exc
    finally:
        if workbook is not None:
            workbook.close()
    return {"format": "xlsx", "valid": True, "sheets": len(sheets)}


def validate_pdf(path: Path) -> dict:
    path = Path(path)
    if not path.is_file():
        raise UserError("PDF 文件不存在。")
    data = path.read_bytes()
    if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-4096:]:
        raise UserError("输出文件不是有效的 PDF 文档。")
    try:
        from pypdf import PdfReader

        reader = PdfReader(path)
        pages = len(reader.pages)
        if pages < 1:
            raise UserError("PDF 没有页面，已停止保存。")
        _ = reader.pages[0].extract_text() or ""
    except UserError:
        raise
    except Exception as exc:
        raise UserError("PDF 文件损坏或无法读取。") from exc
    return {"format": "pdf", "valid": True, "pages": pages}


def validate_file(path: Path, ext: str | None = None) -> dict:
    target = Path(path)
    suffix = (ext or target.suffix).lower().lstrip(".")
    validators = {
        "docx": validate_docx,
        "pptx": validate_pptx,
        "xlsx": validate_xlsx,
        "pdf": validate_pdf,
    }
    validator = validators.get(suffix)
    if validator is None:
        raise UserError(f"不支持的输出格式：{suffix or '未知'}。")
    return validator(target)
