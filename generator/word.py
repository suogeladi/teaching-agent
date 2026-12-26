"""将教学 Markdown 转换为可编辑的 Word 标题、列表、表格和链接。"""
from urllib.parse import urlsplit
from pathlib import Path
from tempfile import NamedTemporaryFile

import mistune
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

parse = mistune.create_markdown(renderer="ast", plugins=["table"])


def inline(p, nodes, bold=False, italic=False):
    for node in nodes:
        kind = node["type"]
        if kind == "link":
            url = node["attrs"]["url"]
            if urlsplit(url).scheme not in {"https", "http"}:
                inline(p, node["children"])
                continue
            link = OxmlElement("w:hyperlink")
            link.set(qn("r:id"), p.part.relate_to(url, RT.HYPERLINK, is_external=True))
            run = p.add_run("".join(t.get("raw", "") for t in node["children"]))
            run.font.color.rgb = RGBColor.from_string("165B7E")
            run.underline = True
            link.append(run._r)
            p._p.append(link)
        elif "children" in node:
            inline(p, node["children"], bold or kind == "strong", italic or kind == "emphasis")
        else:
            run = p.add_run(node.get("raw", "\n" if kind in ("linebreak", "softbreak") else ""))
            if bold:
                run.bold = True
            if italic:
                run.italic = True
            if kind in ("codespan", "block_code"):
                run.font.name = "Consolas"
                run.font.size = Pt(10.5)


def export(md, destination):
    if not md.strip():
        raise ValueError("Markdown 内容为空。")
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(2.4)
    section.top_margin = section.bottom_margin = Cm(2.1)
    for name, size in [("Normal", 12), ("Title", 19), ("Heading 1", 15),
                       ("Heading 2", 14), ("Heading 3", 13)]:
        style = doc.styles[name]
        style.font.name = "Times New Roman"
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string("152C40")
        fonts = style.element.rPr.rFonts
        for attr in list(fonts.attrib):
            if "theme" in attr.lower():
                del fonts.attrib[attr]
        fonts.set(qn("w:eastAsia"), "宋体" if name == "Normal" else "黑体")
        fmt = style.paragraph_format
        fmt.space_before = Pt(9 if name.startswith("Heading") else 0)
        fmt.space_after = Pt(5)
        fmt.line_spacing = 1.2
        for border in style.element.xpath("./w:pPr/w:pBdr"):
            border.getparent().remove(border)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    page = OxmlElement("w:fldSimple")
    page.set(qn("w:instr"), "PAGE")
    footer._p.append(page)
    references = False
    for node in parse(md):
        kind, children = node["type"], node.get("children", [])
        if kind == "heading":
            level = node["attrs"]["level"] - 1
            p = doc.add_heading("", level)
            inline(p, children)
            if level == 1 and p.text.strip() == "参考答案":
                p.paragraph_format.page_break_before = True
            if level == 0:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            references = p.text.strip() == "参考来源"
        elif kind == "list":
            style = "List Number" if node["attrs"]["ordered"] else "List Bullet"
            for item in children:
                inline(doc.add_paragraph(style=style), item["children"])
        elif kind == "table":
            header, body = children
            table = doc.add_table(rows=0, cols=len(header["children"]))
            table.style = "Light Shading Accent 1"
            for row in [header, *body["children"]]:
                for cell, data in zip(table.add_row().cells, row["children"]):
                    inline(cell.paragraphs[0], data["children"], row is header)
        elif kind == "block_code":
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.6)
            inline(p, [dict(node, raw=node["raw"].rstrip())])
        elif kind != "blank_line":
            p = doc.add_paragraph()
            inline(p, children or [node])
            if references:
                for run in p.runs:
                    run.font.size = Pt(10.5)
                p.paragraph_format.space_after = Pt(2)
    destination = Path(destination)
    with NamedTemporaryFile(dir=destination.parent, suffix=".docx", delete=False) as handle:
        staging = Path(handle.name)
    try:
        doc.save(staging)
        staging.replace(destination)
    finally:
        staging.unlink(missing_ok=True)
