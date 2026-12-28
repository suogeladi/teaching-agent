"""对话内快捷命令解析、文件格式意图判断与教材依据判定。"""
from __future__ import annotations

import re
from dataclasses import dataclass

from runtime_errors import UserError

COMMANDS = (
    "word", "ppt", "excel", "pdf", "lesson", "lecture", "quiz",
    "knowledge", "grade", "mark", "search",
)
STRICT_RE = re.compile(
    r"(?:根据|依据|按照|参考|结合|从)\s*(?:这份|上传的)?(?:教材|课本|课件|讲义|资料|文档|材料|知识库|附件)"
    r"|(?:教材|课本|资料|课件|讲义|文档)中(?:提到|说|讲|有|写)"
    r"|(?:检索|查一下|查找|搜索)\s*(?:教材|资料|课件|知识库)"
)
GENERATE_ACTION_RE = re.compile(
    r"(?:生成|制作|写|做|创建|整理|导出|转换|转成|转一份|出一份|出题|出卷|"
    r"create|generate|make|export|convert)",
    re.I,
)
GENERATE_OBJECT_RE = re.compile(
    r"(?:教案|讲义|试卷|知识点|word|docx|ppt|pptx|幻灯片|课件|excel|xlsx|表格|"
    r"成绩表|成绩统计|pdf|文档|教学设计|周测|试题|小测|选择题|判断题|简答题|填空题|计算题|证明题|大题|出题|出卷)",
    re.I,
)
WORD_KINDS = ("教案", "讲义", "试卷", "知识点")


@dataclass
class Command:
    name: str
    rest: str


def parse_command(text: str) -> Command | None:
    raw = (text or "").strip()
    match = re.match(r"^/([a-zA-Z]+)(?:\s+(.*))?$", raw, re.S)
    if not match:
        return None
    name = match.group(1).lower()
    if name not in COMMANDS:
        return None
    return Command(name=name, rest=(match.group(2) or "").strip())


def strip_topic(text: str) -> str:
    value = (text or "").strip()
    value = re.sub(r"\s*\d{1,2}\s*(?:页|张|张幻灯片|页幻灯片)\s*", " ", value)
    for _ in range(4):
        new = re.sub(
            r"^\s*(?:请|帮我|麻烦|你|生成|制作|写|做|创建|整理|出一份|出一|"
            r"生成一份|生成一个|一份|一个|关于|有关|针对)\s*",
            "", value,
        )
        if new == value:
            break
        value = new
    for _ in range(2):
        new = re.sub(
            r"^(?:教案|讲义|试卷|知识点|通用文档|文档|教学设计|word|ppt|excel|pdf)"
            r"\s*[:：\-—]?\s*",
            "", value, flags=re.I,
        )
        if new == value:
            break
        value = new
    value = re.sub(r"(?:的)?(?:教案|讲义|试卷|知识点|通用文档|文档|课件|教学设计|演示文稿|幻灯片|表格)\s*$", "", value)
    value = re.sub(r"^(?:一份|一个|关于|有关|的)\s*", "", value)
    value = value.strip(" \t\r\n，,。.!！?？:：;；\"'“”")
    return value


def infer_word_kind(text: str) -> str:
    if "教学设计" in text:
        return "教案"
    if re.search(r"周测|试卷|试题|测验|出卷|出题|选择题|判断题|简答题|填空题|计算题|证明题|大题", text) and not re.search(r"教案|讲义", text):
        return "试卷"
    for kind in WORD_KINDS:
        if kind in text:
            return kind
    return "通用文档"


def parse_pages(text: str, default: int = 15) -> int:
    match = re.search(r"([+-]?\d+(?:\.\d+)?)\s*(?:页|张|slides?)", text or "", re.I)
    if not match:
        return default
    pages = float(match.group(1))
    if not pages.is_integer() or not 3 <= pages <= 30:
        raise UserError("PPT 页数应为 3 到 30 之间的整数。")
    return int(pages)


def parse_grade(text: str) -> tuple[float, float]:
    """只接受两个完整的分数。带标签时允许期末成绩在前。"""
    text = text.strip()
    score = r"([+-]?\d+(?:\.\d+)?)(?:\s*分)?"
    pair = re.fullmatch(rf"{score}(?:\s*[,，、]\s*|\s+){score}", text)
    if pair:
        usual, final = pair.groups()
    else:
        labeled = rf"(平时|期末)(?:成绩)?\s*[为是:：]?\s*{score}"
        pair = re.fullmatch(rf"{labeled}(?:\s*[,，、])?\s*{labeled}", text)
        if not pair or pair[1] == pair[3]:
            raise UserError("请提供平时和期末两项成绩，例如 /grade 85 90。")
        usual, final = (pair[2], pair[4]) if pair[1] == "平时" else (pair[4], pair[2])

    usual, final = float(usual), float(final)
    if not (0 <= usual <= 100 and 0 <= final <= 100):
        raise UserError("平时成绩和期末成绩应在 0 到 100 之间。")
    return usual, final


def requires_evidence(question: str, *, explicit_bases: int = 0, explicit_docs: int = 0) -> bool:
    if explicit_bases > 0 or explicit_docs > 0:
        return True
    return bool(STRICT_RE.search(question or ""))


def is_generation_request(question: str) -> bool:
    text = question or ""
    action = GENERATE_ACTION_RE.search(text)
    if not action or not GENERATE_OBJECT_RE.search(text):
        return False
    # “教案怎么写”需要讲解，“写一份教案”才需要交付文件。
    return not re.search(r"如何|怎样|怎么|为什么", text[:action.start()])


def explode_topic(text: str) -> str:
    """从自然语言中提取一个可用于文件名和检索的主题。"""
    value = strip_topic(text)
    value = re.sub(r"^(?:请|帮我|麻烦)?\s*(?:根据|依据|结合)?\s*(?:教材|课本|课件|资料|知识库)?\s*(?:生成|制作|写|做|创建|整理|出一份)?", "", value)
    value = re.sub(r"^(?:关于|有关|针对)\s*", "", value)
    value = re.sub(r"(?:的)?(?:教案|讲义|试卷|知识点|通用文档|文档|课件|教学设计|演示文稿|幻灯片|表格)\s*$", "", value)
    value = value.strip(" \t\r\n，,。.!！?？:：;；")
    return value[:180]
