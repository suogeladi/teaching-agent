"""工作台技能。个人技能只包含 Markdown 指令，不加载脚本。"""
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from examples.day6 import read_skill, read_skills
from runtime_errors import UserError


class Skill(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(pattern=r"^[\u4e00-\u9fffA-Za-z0-9_-]{1,48}$")
    description: str = Field(min_length=1, max_length=240)
    triggers: str = Field(default="", max_length=300)
    body: str = Field(min_length=1, max_length=12000)

    def markdown(self):
        header = {"name": self.name, "description": self.description,
                  "metadata": {"triggers": self.triggers}}
        return "---\n" + yaml.safe_dump(header, allow_unicode=True, sort_keys=False) + "---\n" + self.body + "\n"


def skill_path(root: Path, name: str):
    if (not re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9_-]{1,48}", name)
            or re.fullmatch(r"con|prn|aux|nul|com[0-9]|lpt[0-9]", name, re.I)):
        raise UserError("技能名称应为 1–48 个汉字、字母、数字、下划线或短横线，且不能使用系统保留名。")
    path = root / name / "SKILL.md"
    if path.resolve() != root.resolve() / name / "SKILL.md":
        raise UserError("技能目录不能使用链接。")
    return path


def catalogue(root: Path):
    skills = {}
    errors = []
    for name, item in read_skills().items():
        skills[name] = dict(name=name, description=item["description"], body=item["body"],
                            triggers=item["metadata"]["triggers"], builtin=True)
    reserved = {name.casefold() for name in skills}
    for path in sorted(root.glob("*/SKILL.md")):
        name = path.parent.name
        try:
            skill_path(root, name)
            if name.casefold() in reserved or path.stat().st_size > 65536:
                raise ValueError
            info = read_skill(path)
            skill = Skill(name=name, description=info["description"], body=info["body"],
                          triggers=info.get("metadata", {}).get("triggers", ""))
            skills[name] = dict(**skill.model_dump(), builtin=False)
            reserved.add(name.casefold())
        except (OSError, ValueError, TypeError, KeyError, AttributeError, yaml.YAMLError):
            errors.append(f"已跳过 {name}/SKILL.md，请检查文件名、格式和长度。")
    return skills, errors


def save_skill(root: Path, data: dict, *, update: bool):
    try:
        skill = Skill.model_validate(data)
    except ValidationError as exc:
        field = exc.errors()[0]["loc"][0]
        raise UserError({"name": "名称限 1–48 个汉字、字母、数字、短横线或下划线。",
                         "description": "请填写技能描述，最多 240 字。",
                         "triggers": "触发词最多 300 字。",
                         "body": "请填写技能指令，最多 12000 字。"}[field]) from None
    path = skill_path(root, skill.name)
    if skill.name.casefold() in {key.casefold() for key in read_skills()}:
        raise UserError("内置技能只读，请使用其他名称。")
    if update and (not path.is_file() or path.parent.resolve().name != skill.name):
        raise UserError("技能不存在，请刷新后重试。")
    if not update and path.exists():
        raise UserError("同名技能已存在，请换一个名称。")
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
        f.write(skill.markdown())
    temporary = Path(f.name)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def select_skill(skills, question):
    """显式选择优先，否则取最长触发词。同长度优先个人技能。"""
    parts = question.split(maxsplit=2)
    if parts[0] == "/skill":
        if len(parts) < 3:
            raise UserError("请输入 /skill 技能名 任务内容。")
        skill = skills.get(parts[1])
        if not skill or not skill["enabled"]:
            raise UserError("该技能不存在或已停用，请在技能中心检查。")
        return skill, parts[2]

    # 文档快捷命令也按中文任务名匹配，保留原始问题交给命令解析器。
    aliases = {"/quiz": "试卷", "/lecture": "讲义"}
    text = (aliases.get(parts[0], "") + " " + question).casefold()
    matches = []
    for skill in skills.values():
        if not skill["enabled"]:
            continue
        for word in re.split(r"[,，|\n]", skill["triggers"]):
            word = word.strip().casefold()
            if word and word in text:
                matches.append((len(word), not skill["builtin"], skill["name"]))
    if not matches:
        return None, question
    _, _, name = max(matches)
    return skills[name], question
