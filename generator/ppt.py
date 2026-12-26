"""生成统一版式、可编辑的 PowerPoint 教学幻灯片（16:9）。"""
from __future__ import annotations

import json
import re
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from runtime_errors import UserError

FONT = "Microsoft YaHei"
INK = "152C40"
BRAND = "6C5CE7"
BRAND_DARK = "4B3CC4"
ACCENT = "EEF2FF"
LIGHT = "F7F8FC"
MUTED = "5B6B7C"
WHITE = "FFFFFF"
ORANGE = "F97316"
GREEN = "10B981"
LAYOUTS = {"cover", "section", "content", "case", "exercise", "summary"}
SLIDE_W = 13.333
SLIDE_H = 7.5


def _rgb(value: str) -> RGBColor:
    return RGBColor.from_string(value.replace("#", "").upper())


def _clean_text(value, limit: int = 500) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        value = "；".join(str(item) for item in value)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(value))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def _clean_bullets(value, max_items: int = 6, item_limit: int = 100) -> list[str]:
    if isinstance(value, str):
        raw = re.split(r"[\n；;]+|(?:^|\s)[-*•]\s*", value)
    elif isinstance(value, (list, tuple)):
        raw = list(value)
    else:
        raw = []
    bullets: list[str] = []
    for item in raw:
        text = _clean_text(item, item_limit)
        if text:
            bullets.append(text)
    if len(bullets) > max_items:
        bullets = bullets[:max_items]
        bullets[-1] = bullets[-1].rstrip("。；;") + "…"
    return bullets


def _parse_json(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        text = raw.strip()
        fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
        if fenced:
            text = fenced.group(1).strip()
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            text = text[start:end + 1]
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise UserError("PPT 内容不是有效 JSON，请重试。") from exc
        if isinstance(data, dict):
            return data
    raise UserError("PPT 内容结构无效，请重试。")


def _material_bullets(material: list[str] | None, topic: str) -> list[str]:
    bullets: list[str] = []
    for block in material or []:
        for sentence in re.split(r"(?<=[。！？!?；;])\s*|\n+", str(block)):
            text = _clean_text(sentence, 72)
            if len(text) >= 8 and topic.lower()[:2] not in text.lower()[:2] or len(text) >= 12:
                if text and text not in bullets:
                    bullets.append(text)
            if len(bullets) >= 12:
                break
        if len(bullets) >= 12:
            break
    if len(bullets) < 3:
        base = _clean_text(topic, 40) or "本课主题"
        bullets += [
            f"理解{base}的核心概念与适用场景",
            f"掌握{base}的关键步骤和常见方法",
            f"能够结合实例分析并解决{base}相关问题",
        ]
    return bullets[:12]


def _from_sections(data: dict, topic: str, material: list[str] | None) -> list[dict]:
    slides: list[dict] = []
    sections = data.get("sections")
    if not isinstance(sections, list):
        return slides
    for section in sections:
        if not isinstance(section, dict):
            continue
        title = _clean_text(section.get("title"), 60) or topic
        slides.append({"layout": "section", "title": title, "bullets": [], "notes": ""})
        body = section.get("bullets") or section.get("points") or section.get("content")
        if body:
            slides.append({"layout": "content", "title": f"{title} · 要点",
                           "bullets": _clean_bullets(body, 6, 90), "notes": ""})
        if section.get("case"):
            slides.append({"layout": "case", "title": f"{title} · 案例",
                           "bullets": _clean_bullets(section["case"], 5, 90), "notes": ""})
        if section.get("exercise"):
            slides.append({"layout": "exercise", "title": f"{title} · 练习",
                           "bullets": _clean_bullets(section["exercise"], 5, 90), "notes": ""})
    return slides


def _normalize_slide(item, topic: str) -> dict | None:
    if not isinstance(item, dict):
        return None
    layout = str(item.get("layout") or "content").strip().lower()
    if layout not in LAYOUTS:
        layout = "content"
    title = _clean_text(item.get("title"), 60) or _clean_text(topic, 60)
    subtitle = _clean_text(item.get("subtitle"), 120)
    bullets = _clean_bullets(item.get("bullets") or item.get("points") or [], 6, 100)
    if not bullets and layout in {"content", "case", "exercise", "summary"}:
        fallback = _clean_text(item.get("text") or item.get("content") or "", 500)
        if fallback:
            bullets = _clean_bullets(fallback, 5, 100)
    notes = _clean_text(item.get("notes"), 500)
    return {"layout": layout, "title": title, "subtitle": subtitle,
            "bullets": bullets, "notes": notes}


def compose_plan(raw, pages: int, topic: str, material: list[str] | None = None) -> dict:
    """把模型返回的幻灯片内容整理为严格 pages 页的结构。"""
    pages = max(3, min(30, int(pages)))
    data = _parse_json(raw)
    topic_text = _clean_text(data.get("title"), 60) or _clean_text(topic, 60) or "教学演示"
    subtitle = _clean_text(data.get("subtitle"), 120) or f"{topic_text} · 知课 AI"
    title = _clean_text(data.get("title"), 60) or topic_text
    raw_slides = data.get("slides")
    slides: list[dict] = []
    if isinstance(raw_slides, list):
        for item in raw_slides:
            slide = _normalize_slide(item, topic_text)
            if slide:
                slides.append(slide)
    if not slides:
        slides = _from_sections(data, topic_text, material)
    if not slides:
        raise UserError("模型没有返回可用的 PPT 页面内容，请重试。")

    pool = _material_bullets(material, topic_text)

    # 确保封面与总结页。
    if slides[0]["layout"] != "cover":
        slides.insert(0, {"layout": "cover", "title": title, "subtitle": subtitle,
                          "bullets": [], "notes": ""})
    else:
        slides[0]["title"] = title
        if not slides[0]["subtitle"]:
            slides[0]["subtitle"] = subtitle
    if slides[-1]["layout"] != "summary":
        slides.append({"layout": "summary", "title": "总结与回顾",
                       "subtitle": "", "bullets": pool[:4] if pool else ["回顾本课核心内容"],
                       "notes": "总结本课重点并布置课后任务。"})

    # 为内容页补充要点，避免出现空白页。
    for index, slide in enumerate(slides):
        if slide["layout"] in {"content", "case", "exercise", "summary"} and not slide["bullets"]:
            slide["bullets"] = pool[(index * 2) % len(pool):][:3] or ["结合课程内容展开讨论"]

    # 保留封面和总结，不循环复制模板凑页数。
    if len(slides) < pages:
        raise UserError(f"只有 {len(slides)} 页可用内容，未达到 {pages} 页。请补充资料或减少页数。")
    slides = slides[:pages - 1] + [slides[-1]]
    seen = set()
    for i, slide in enumerate(slides, 1):
        key = (slide["title"], tuple(slide["bullets"]))
        if key in seen:
            raise UserError(f"PPT 第 {i} 页与前文内容重复，请补充资料或重新生成。")
        seen.add(key)

    # 页数不少于 5 时，保证包含分节、案例与练习。
    if pages >= 5:
        middle = list(range(1, len(slides) - 1))
        def ensure(layout: str, title_prefix: str, preferred_index: int):
            if any(s["layout"] == layout for s in slides):
                return
            candidates = [i for i in middle if slides[i]["layout"] == "content"]
            target = preferred_index if preferred_index in candidates else (candidates[0] if candidates else None)
            if target is None:
                target = middle[min(len(middle) - 1, max(0, preferred_index))] if middle else None
            if target is None:
                return
            slides[target]["layout"] = layout
            if not slides[target]["title"].startswith(title_prefix):
                slides[target]["title"] = f"{title_prefix}{slides[target]['title']}"[:60]
            if not slides[target]["bullets"]:
                slides[target]["bullets"] = pool[:3]

        ensure("section", "分节 · ", 1)
        ensure("case", "案例 · ", max(1, pages // 3))
        ensure("exercise", "练习 · ", max(1, (pages * 2) // 3))

    return {"title": title, "subtitle": subtitle, "slides": slides}


def _set_font(run, size: float, color: str, bold: bool = False):
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = _rgb(color)


def _rect(slide, x, y, w, h, fill: str, line: str | None = None):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = _rgb(fill)
    if line:
        shape.line.color.rgb = _rgb(line)
    else:
        shape.line.fill.background()
    try:
        shape.shadow.inherit = False
    except Exception:
        pass
    return shape


def _text(slide, x, y, w, h, text: str, size: float, color: str,
          bold: bool = False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = Inches(0.02)
    frame.margin_top = frame.margin_bottom = Inches(0.01)
    frame.vertical_anchor = anchor
    paragraph = frame.paragraphs[0]
    paragraph.alignment = align
    run = paragraph.add_run()
    run.text = text
    _set_font(run, size, color, bold)
    return box


def _fit_bullets(slide, x, y, w, h, bullets: list[str], *, color: str = INK,
                 accent: str = BRAND, base_size: float = 24, min_size: float = 14,
                 numbered: bool = False):
    bullets = [b for b in bullets if b][:6]
    if not bullets:
        bullets = ["结合课程内容展开讨论"]
    bullets = [b if len(b) <= 100 else b[:99] + "…" for b in bullets]
    available_pt = h * 72
    size = base_size
    while size > min_size:
        lines = 0
        approx_chars = max(8, int((w * 72) / (size * 1.08)))
        for bullet in bullets:
            lines += max(1, -(-len(bullet) // approx_chars))
        needed = lines * size * 1.48 + len(bullets) * 6
        if needed <= available_pt:
            break
        size -= 1
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = Inches(0.04)
    frame.margin_top = frame.margin_bottom = Inches(0.02)
    for index, bullet in enumerate(bullets):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.space_after = Pt(max(4, size * 0.45))
        paragraph.line_spacing = 1.18
        prefix = f"{index + 1}. " if numbered else "• "
        marker = paragraph.add_run()
        marker.text = prefix
        _set_font(marker, size, accent, True)
        run = paragraph.add_run()
        run.text = bullet
        _set_font(run, size, color, False)
    return box


def _chrome(slide, topic: str, page: int, pages: int, accent: str = BRAND):
    _rect(slide, 0, 0, SLIDE_W, SLIDE_H, LIGHT)
    _rect(slide, 0, 0, 0.16, SLIDE_H, accent)
    _text(slide, 0.55, 7.05, 8.5, 0.3, f"知课 AI · {topic}"[:60], 10, MUTED)
    _text(slide, 11.6, 7.05, 1.2, 0.3, f"{page} / {pages}", 10, MUTED, align=PP_ALIGN.RIGHT)


def _footer_line(slide, accent: str):
    _rect(slide, 0.55, 1.18, SLIDE_W - 1.1, 0.035, accent)


def build_pptx(plan: dict, destination: Path) -> dict:
    """将已验证的幻灯片计划渲染为可编辑 PPTX。"""
    slides_plan = plan.get("slides") or []
    pages = len(slides_plan)
    if pages < 1:
        raise UserError("PPT 没有可生成的页面。")
    deck = Presentation()
    deck.slide_width = Inches(SLIDE_W)
    deck.slide_height = Inches(SLIDE_H)
    blank = deck.slide_layouts[6]
    topic = _clean_text(plan.get("title"), 50) or "教学演示"
    section_no = 0

    for index, spec in enumerate(slides_plan, 1):
        slide = deck.slides.add_slide(blank)
        layout = spec.get("layout", "content")
        title = _clean_text(spec.get("title"), 60) or topic
        bullets = spec.get("bullets") or []
        subtitle = _clean_text(spec.get("subtitle"), 120)
        if layout == "cover":
            _rect(slide, 0, 0, SLIDE_W, SLIDE_H, INK)
            _rect(slide, 0, 0, 0.35, SLIDE_H, BRAND)
            _rect(slide, 0.85, 1.45, 1.5, 0.09, ORANGE)
            _text(slide, 0.85, 1.85, 11.4, 1.5, title[:44], 50 if len(title) <= 20 else 40,
                  WHITE, True)
            _text(slide, 0.85, 3.75, 11.0, 0.9, subtitle or f"{topic} · 知课 AI 教学课件",
                  22, "D8DDF0")
            _text(slide, 0.85, 5.85, 10.0, 0.45, "知课 AI · 可编辑教学演示文稿", 13, "AAB4D4")
        elif layout == "section":
            section_no += 1
            _rect(slide, 0, 0, SLIDE_W, SLIDE_H, INK)
            _rect(slide, 0, 0, SLIDE_W, 0.16, BRAND)
            _text(slide, 0.9, 2.2, 2.2, 1.1, f"{section_no:02d}", 60, "8B93FF", True)
            _text(slide, 0.9, 3.25, 11.2, 1.4, title[:46], 40 if len(title) <= 22 else 32,
                  WHITE, True)
            if subtitle:
                _text(slide, 0.9, 4.8, 11.0, 0.7, subtitle, 18, "C7CEE8")
            _text(slide, 0.9, 6.5, 8.0, 0.35, f"知课 AI · {topic}"[:60], 11, "8E99BB")
            _text(slide, 11.4, 6.5, 1.3, 0.35, f"{index} / {pages}", 11, "8E99BB",
                  align=PP_ALIGN.RIGHT)
        else:
            accent = {"case": ORANGE, "exercise": GREEN, "summary": BRAND}.get(layout, BRAND)
            title_prefix = {"case": "案例分析", "exercise": "课堂练习",
                            "summary": "总结与回顾"}.get(layout)
            _chrome(slide, topic, index, pages, accent)
            heading = title if (layout == "content" or len(topic) == 0) else (
                title if title.startswith((title_prefix or "")) else f"{title_prefix} · {title}"
            )
            heading = heading[:44]
            _text(slide, 0.55, 0.35, 11.8, 0.75, heading,
                  30 if len(heading) <= 20 else 25, INK, True, anchor=MSO_ANCHOR.MIDDLE)
            _footer_line(slide, accent)
            body_top = 1.45
            body_height = 5.35
            if layout in {"case", "exercise"}:
                _rect(slide, 0.45, body_top - 0.1, 12.4, body_height + 0.25, WHITE, "E4E8F2")
                _rect(slide, 0.45, body_top - 0.1, 0.12, body_height + 0.25, accent)
                _fit_bullets(slide, 0.85, body_top + 0.05, 11.7, body_height - 0.25, bullets,
                             accent=accent, base_size=23, min_size=14,
                             numbered=layout == "exercise")
            else:
                _fit_bullets(slide, 0.75, body_top + 0.05, 11.8, body_height, bullets,
                             accent=accent, base_size=24, min_size=14)
        notes = _clean_text(spec.get("notes"), 500)
        if notes:
            try:
                slide.notes_slide.notes_text_frame.text = notes
            except Exception:
                pass

    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    deck.save(destination)
    return {"slides": pages}
