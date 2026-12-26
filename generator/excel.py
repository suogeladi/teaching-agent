"""生成可编辑 Excel 表格、公式、样式及成绩统计。"""
from __future__ import annotations

import csv
import json
import math
import re
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter, quote_sheetname

from runtime_errors import UserError

MAX_ROWS = 1000
MAX_COLUMNS = 30
FONT = "Microsoft YaHei"
BRAND = "6C5CE7"
INK = "152C40"
HEADER_FILL = PatternFill("solid", fgColor="EEF2FF")
TITLE_FILL = PatternFill("solid", fgColor="152C40")
FORMULA_FILL = PatternFill("solid", fgColor="FFF7ED")
THIN = Side(style="thin", color="D5DCE8")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _clean_text(value, limit: int = 32000) -> str:
    text = ILLEGAL.sub("", str(value))
    return text[:limit]


def _formula_like(text: str) -> bool:
    return text.lstrip("\ufeff").startswith(("=", "+", "-", "@", "\t", "\r"))


def _numeric(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _set_untrusted(cell, value) -> None:
    """写入不可信数据：数值保持数值，公式样字符串强制按文本保存。"""
    if value is None:
        cell.value = None
        return
    if isinstance(value, bool):
        cell.value = value
        return
    if _numeric(value):
        cell.value = value
        return
    text = _clean_text(value)
    if text == "":
        cell.value = None
        return
    if _formula_like(text):
        cell.value = text
        cell.data_type = "s"
        cell.quotePrefix = True
    else:
        cell.value = text


def _sanitize_sheet(name: str, fallback: str = "工作表") -> str:
    cleaned = re.sub(r"[\[\]:*?/\\]", "", _clean_text(name, 31)).strip() or fallback
    return cleaned[:31]


def _coerce_number(text: str):
    stripped = text.strip()
    # 保留前导零的学号和公式样文本。
    if not re.fullmatch(r"-?(?:0|[1-9]\d{0,8})(?:\.\d+)?", stripped):
        return text
    return float(stripped) if "." in stripped else int(stripped)


def _display_width(text: str) -> int:
    return sum(2 if ord(ch) > 127 else 1 for ch in text)


def build_workbook(destination: Path, title: str, sheet_name: str,
                   headers: list, rows: list, *, note: str = "") -> dict:
    headers_text = [_clean_text(header, 80).strip() or f"列 {i}" for i, header in enumerate(headers, 1)]
    if not headers_text or len(headers_text) > MAX_COLUMNS:
        raise UserError(f"Excel 表头数量应在 1 到 {MAX_COLUMNS} 列之间。")
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise UserError(f"Excel 数据行数应在 {MAX_ROWS} 行以内。")
    columns = len(headers_text)
    clean_rows: list[list] = []
    for row in rows:
        if not isinstance(row, (list, tuple)):
            raise UserError("Excel 数据行格式无效。")
        if len(row) > columns:
            raise UserError("数据列数超过表头，请检查表格。")
        values = list(row)
        values += [None] * (columns - len(values))
        clean_rows.append(values)

    numeric_columns = [i for i in range(columns) if any(_numeric(row[i]) for row in clean_rows)]

    usual_index = next((i for i, header in enumerate(headers_text) if "平时" in header), None)
    final_index = next((i for i, header in enumerate(headers_text) if "期末" in header), None)
    if usual_index is not None and final_index is not None:
        for index, row in enumerate(clean_rows, 1):
            for col in (usual_index, final_index):
                if not _numeric(row[col]) or not 0 <= row[col] <= 100:
                    raise UserError(f"第 {index} 条数据的{headers_text[col]}应为 0 到 100 的数字。")
    has_total = any(re.search(r"总评|总成绩|加权", header) for header in headers_text)
    add_weighted = usual_index is not None and final_index is not None and not has_total
    if add_weighted:
        headers_text.append("总评（平时30%+期末70%）")
        numeric_columns.append(columns)

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = _sanitize_sheet(sheet_name, "表格")
    last_col = len(headers_text)
    last_col_letter = get_column_letter(last_col)

    sheet.merge_cells(f"A1:{last_col_letter}1")
    sheet["A1"] = _clean_text(title, 120) or "数据表"
    sheet["A1"].font = Font(name=FONT, size=16, bold=True, color="FFFFFF")
    sheet["A1"].fill = TITLE_FILL
    sheet["A1"].alignment = Alignment(horizontal="left", vertical="center")
    sheet.row_dimensions[1].height = 32

    for col_index, header in enumerate(headers_text, 1):
        cell = sheet.cell(row=2, column=col_index)
        _set_untrusted(cell, header)
        cell.font = Font(name=FONT, size=11, bold=True, color=INK)
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    sheet.row_dimensions[2].height = 24

    for row_offset, values in enumerate(clean_rows):
        row_number = row_offset + 3
        for col_index in range(columns):
            cell = sheet.cell(row=row_number, column=col_index + 1)
            _set_untrusted(cell, values[col_index])
            cell.border = BORDER
            cell.font = Font(name=FONT, size=11)
            cell.alignment = Alignment(vertical="center")
            if _numeric(cell.value):
                cell.number_format = "0.00"
        if add_weighted:
            usual_col = get_column_letter(usual_index + 1)
            final_col = get_column_letter(final_index + 1)
            cell = sheet.cell(row=row_number, column=last_col)
            cell.value = f"=ROUND({usual_col}{row_number}*0.3+{final_col}{row_number}*0.7,2)"
            cell.number_format = "0.00"
            cell.fill = FORMULA_FILL
            cell.font = Font(name=FONT, size=11, bold=True, color="9A3412")
            cell.border = BORDER
            cell.alignment = Alignment(horizontal="center", vertical="center")

    sheet.freeze_panes = "A3"
    if clean_rows:
        sheet.auto_filter.ref = f"A2:{last_col_letter}{len(clean_rows) + 2}"
    for col_index in range(1, last_col + 1):
        longest = _display_width(headers_text[col_index - 1])
        for row in clean_rows:
            value = row[col_index - 1] if col_index - 1 < len(row) else ""
            if value is not None:
                longest = max(longest, _display_width(str(value)))
        sheet.column_dimensions[get_column_letter(col_index)].width = max(9, min(38, longest + 3))

    stats = workbook.create_sheet("统计分析")
    stats.merge_cells("A1:F1")
    stats["A1"] = f"{_clean_text(title, 60)} · 统计分析"
    stats["A1"].font = Font(name=FONT, size=15, bold=True, color="FFFFFF")
    stats["A1"].fill = TITLE_FILL
    stats["A1"].alignment = Alignment(horizontal="left", vertical="center")
    stats.row_dimensions[1].height = 30
    stat_headers = ["字段", "平均分", "最高分", "最低分", "及格人数", "及格率"]
    for col, header in enumerate(stat_headers, 1):
        cell = stats.cell(row=2, column=col, value=header)
        cell.font = Font(name=FONT, size=11, bold=True, color=INK)
        cell.fill = HEADER_FILL
        cell.border = BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center")
    if clean_rows and numeric_columns:
        for offset, col_index in enumerate(numeric_columns):
            row = 3 + offset
            letter = get_column_letter(col_index + 1)
            data_range = f"{quote_sheetname(sheet.title)}!${letter}$3:${letter}${len(clean_rows) + 2}"
            stats.cell(row=row, column=1, value=headers_text[col_index])
            formulas = [
                f"=ROUND(AVERAGE({data_range}),2)",
                f"=MAX({data_range})",
                f"=MIN({data_range})",
                f'=COUNTIF({data_range},">=60")',
                f'=IF(COUNT({data_range})=0,"",ROUND(COUNTIF({data_range},">=60")/COUNT({data_range}),4))',
            ]
            for col, formula in enumerate(formulas, 2):
                cell = stats.cell(row=row, column=col, value=formula)
                cell.fill = FORMULA_FILL
                cell.font = Font(name=FONT, size=11, color=INK)
                cell.number_format = "0.00%" if col == 6 else "0.00"
            for col in range(1, 7):
                cell = stats.cell(row=row, column=col)
                cell.border = BORDER
                cell.alignment = Alignment(horizontal="center" if col > 1 else "left",
                                           vertical="center")
        note_row = 3 + len(numeric_columns) + 1
        stats.cell(row=note_row, column=1,
                   value="说明：统计公式引用原始工作表，原始单元格按不可信文本处理，不会执行公式。")
        stats.cell(row=note_row, column=1).font = Font(name=FONT, size=10, color="64748B")
    else:
        stats["A3"] = "未识别到数值列，无法生成统计公式。"
        stats["A3"].font = Font(name=FONT, size=11, color="64748B")
    if note:
        stats.cell(row=stats.max_row + 2, column=1, value=_clean_text(note, 500))
    for col, width in enumerate([24, 14, 14, 14, 14, 14], 1):
        stats.column_dimensions[get_column_letter(col)].width = width
    stats.freeze_panes = "A3"

    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(destination)
    return {
        "rows": len(clean_rows),
        "columns": last_col,
        "formulas": len(clean_rows) + len(numeric_columns) * 5 if add_weighted else len(numeric_columns) * 5,
    }


def _parse_model_spec(raw, fallback_title: str) -> dict:
    if isinstance(raw, dict):
        data = raw
    elif isinstance(raw, str):
        text = raw.strip()
        fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
        if fenced:
            text = fenced.group(1).strip()
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            text = text[start:end + 1]
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise UserError("Excel 表格内容不是有效 JSON，请重试。") from exc
    else:
        raise UserError("Excel 表格内容格式无效，请重试。")
    if not isinstance(data, dict):
        raise UserError("Excel 表格内容格式无效，请重试。")
    headers = data.get("headers") or data.get("columns")
    rows = data.get("rows") or data.get("data")
    if not isinstance(headers, list) or not isinstance(rows, list) or not headers:
        raise UserError("模型没有返回有效的表头和数据行，请重试。")
    if not rows:
        raise UserError("Excel 表格没有数据行，请重试。")
    title = _clean_text(data.get("title"), 120) or fallback_title
    sheet_name = _clean_text(data.get("sheet"), 31) or "表格"
    return {"title": title, "sheet": sheet_name, "headers": headers, "rows": rows}


def generate_from_spec(raw, destination: Path, fallback_title: str = "数据表") -> dict:
    spec = _parse_model_spec(raw, fallback_title)
    return build_workbook(destination, spec["title"], spec["sheet"],
                          spec["headers"], spec["rows"])


def _read_rows(records) -> list[list]:
    """首个非空行是表头。超限或多出无标题数据时拒绝整个文件。"""
    rows = []
    for record in records:
        row = list(record)
        while row and row[-1] in (None, ""):
            row.pop()
        if not row:
            continue
        if len(row) > MAX_COLUMNS:
            raise UserError(f"表格超过 {MAX_COLUMNS} 列，请拆分后上传。")
        if rows and len(row) > len(rows[0]):
            raise UserError(f"第 {len(rows)} 条数据的列数超过表头，请检查表格。")
        if len(rows) > MAX_ROWS:  # 已读取表头和 MAX_ROWS 条数据
            raise UserError(f"数据超过 {MAX_ROWS} 行，请拆分后上传。")
        rows.append([_coerce_number(v) if isinstance(v, str) else v for v in row])
    if len(rows) < 2:
        raise UserError("上传的表格缺少表头或数据行。")
    return rows


def _read_table(source: Path, ext: str) -> tuple[str, list[list]]:
    ext = ext.lower().lstrip(".")
    if ext == "csv":
        try:
            with source.open(encoding="utf-8-sig", newline="") as f:
                return "成绩表", _read_rows(csv.reader(f, strict=True))
        except (UnicodeError, csv.Error) as exc:
            raise UserError("CSV 格式或编码有误，请检查分隔符并使用 UTF-8。") from exc
    if ext != "xlsx":
        raise UserError("成绩表仅支持 XLSX 或 CSV 文件。")
    workbook = load_workbook(source, read_only=True, data_only=False)
    try:
        sheet = workbook.active or workbook.worksheets[0]
        sheet.reset_dimensions()  # 按实际单元格读取，不依赖文件声明的行列范围
        return sheet.title, _read_rows(sheet.iter_rows(values_only=True))
    finally:
        workbook.close()


def generate_from_source(source: Path, ext: str, destination: Path,
                         title: str = "", note: str = "") -> dict:
    source = Path(source)
    sheet, rows = _read_table(source, ext)
    headers = [str(v) if v is not None else "" for v in rows[0]]
    fallback = source.stem if ext.lower().lstrip(".") == "csv" else sheet
    return build_workbook(destination, title or fallback, sheet, headers, rows[1:],
                          note=note or f"数据来源：{source.name}")


def preview_table(path: Path, ext: str) -> dict:
    _, rows = _read_table(path, ext)
    return {"rows": len(rows) - 1, "columns": len(rows[0])}
