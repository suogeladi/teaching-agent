"""v0.4.0 文件生成模拟验证：Excel 公式与安全、15 页 PPT、Word 转 PDF。"""
from __future__ import annotations

import csv
import shutil
from pathlib import Path
from uuid import uuid4

import pytest
from openpyxl import Workbook, load_workbook
from pptx import Presentation

from generator.excel import generate_from_source, preview_table
from runtime_errors import UserError
from generator.pdf import convert_to_pdf, find_libreoffice
from generator.ppt import build_pptx, compose_plan
from generator.validation import validate_pdf, validate_pptx, validate_xlsx
from generator.word import export


@pytest.fixture
def tmp_path():
    folder = Path(".pytest-tmp-v040") / uuid4().hex
    folder.mkdir(parents=True, exist_ok=True)
    try:
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _plan(pages: int) -> dict:
    slides = [{"layout": "cover", "title": "Python 列表", "subtitle": "教学课件"}]
    for i in range(1, pages - 1):
        layout = "content"
        if i == 1:
            layout = "section"
        if i == pages // 3:
            layout = "case"
        if i == (pages * 2) // 3:
            layout = "exercise"
        slides.append({
            "layout": layout,
            "title": f"第 {i} 节",
            "bullets": ["列表是有序可变序列", "支持索引与切片", "append 与 extend 的区别"],
            "notes": "课堂讲解",
        })
    slides.append({"layout": "summary", "title": "总结与回顾",
                   "bullets": ["复习核心操作", "完成课后练习"]})
    return {"title": "Python 列表", "subtitle": "教学课件", "slides": slides}


def write_scores(path, rows):
    if path.suffix == ".csv":
        with path.open("w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows(rows)
    else:
        book = Workbook()
        for row in rows:
            book.active.append(row)
        book.save(path)
        book.close()


@pytest.mark.parametrize("ext", ["csv", "xlsx"])
@pytest.mark.parametrize("count", [500, 501, 502, 600, 1000])
def test_import_includes_every_student_in_statistics(tmp_path, ext, count):
    source, target = tmp_path / f"grades.{ext}", tmp_path / "result.xlsx"
    rows = [[f"学生{i}", 85, 90] for i in range(1, count + 1)]
    write_scores(source, [["姓名", "平时成绩", "期末成绩"], *rows])
    assert preview_table(source, ext) == {"rows": count, "columns": 3}
    assert generate_from_source(source, ext, target)["rows"] == count
    book = load_workbook(target)
    last = count + 2
    assert book.active[f"A{last}"].value == f"学生{count}"
    assert book.active[f"D{last}"].value == f"=ROUND(B{last}*0.3+C{last}*0.7,2)"
    assert "$D$3:$D$" + str(last) in book["统计分析"]["B5"].value
    book.close()


@pytest.mark.parametrize("ext", ["csv", "xlsx"])
@pytest.mark.parametrize("rows", [
    [["姓名"]] + [["学生"]] * 1001,
    [["成绩"] * 31, [90] * 31],
    [["姓名", "平时"], ["学生", 85, 90]],
    [["姓名", "平时", "期末"], ["学生", -5, 90]],
    [["姓名", "平时", "期末"], ["学生", 80, 101]],
    [["姓名", "平时", "期末"], ["学生", 80, None]],
])
def test_bad_table_never_produces_partial_statistics(tmp_path, ext, rows):
    source, target = tmp_path / f"grades.{ext}", tmp_path / "result.xlsx"
    write_scores(source, rows)
    with pytest.raises(UserError):
        generate_from_source(source, ext, target)
    assert not target.exists()


def test_excel_formulas_styles_and_untrusted_formula_text(tmp_path):
    source = tmp_path / "scores.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["姓名", "平时成绩", "期末成绩", "备注"])
    ws.append(["张三", 85, 90, "=SUM(A1:A2)"])
    ws.append(["李四", 70, 80, "正常"])
    wb.save(source)

    target = tmp_path / "result.xlsx"
    info = generate_from_source(source, "xlsx", target)
    assert validate_xlsx(target)["sheets"] == 2
    assert info["rows"] == 2

    check = load_workbook(target, data_only=False)
    main = check.worksheets[0]
    stats = check["统计分析"]
    assert main.cell(row=3, column=5).data_type == "f"
    assert main.cell(row=3, column=5).value.startswith("=ROUND(")
    assert main.cell(row=3, column=4).value == "=SUM(A1:A2)"
    assert main.cell(row=3, column=4).data_type == "s"
    assert main.cell(row=3, column=4).quotePrefix is True
    formulas = [cell.value for row in stats.iter_rows() for cell in row
                if isinstance(cell.value, str) and cell.value.startswith("=")]
    assert any("AVERAGE" in value for value in formulas)
    assert any("COUNTIF" in value for value in formulas)
    assert len(formulas) >= 10
    check.close()


def test_ppt_15_pages_editable_and_valid(tmp_path):
    plan = compose_plan(_plan(15), 15, "Python 列表",
                        material=["Python 列表支持 append 和 extend。", "列表索引从 0 开始。"])
    assert len(plan["slides"]) == 15
    assert plan["slides"][0]["layout"] == "cover"
    assert plan["slides"][-1]["layout"] == "summary"
    layouts = {slide["layout"] for slide in plan["slides"]}
    assert {"section", "case", "exercise"} <= layouts

    target = tmp_path / "lesson.pptx"
    build_pptx(plan, target)
    assert validate_pptx(target)["slides"] == 15
    deck = Presentation(target)
    assert len(deck.slides) == 15
    assert all(any(shape.has_text_frame and shape.text_frame.text.strip()
                   for shape in slide.shapes) for slide in deck.slides)


def test_ppt_rejects_short_or_duplicated_plans():
    with pytest.raises(UserError, match="页"):
        compose_plan(_plan(3), 15, "Python 列表", material=["列表支持索引和切片。"])
    repeated = _plan(15)
    repeated["slides"][3] = repeated["slides"][2].copy()
    with pytest.raises(UserError, match="重复"):
        compose_plan(repeated, 15, "Python 列表")


def test_pdf_conversion_from_docx(tmp_path):
    if find_libreoffice() is None:
        pytest.skip("本机未安装 LibreOffice")
    docx = tmp_path / "lesson.docx"
    export("# 教案\n\n## 教学目标\n\n理解 Python 列表。\n", docx)
    pdf = tmp_path / "lesson.pdf"
    info = convert_to_pdf(docx, pdf, tmp_path / "work")
    assert info["pages"] >= 1
    assert validate_pdf(pdf)["valid"] is True
    assert pdf.read_bytes().startswith(b"%PDF-")
    assert docx.read_bytes().startswith(b"PK")
