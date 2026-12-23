"""AI 教学助手的 Prompt 模板与默认示例数据。"""

from __future__ import annotations

from langchain_core.prompts import ChatPromptTemplate, PromptTemplate

OUTPUT_SECTIONS: tuple[str, ...] = (
    "知识点解释",
    "通俗类比",
    "代码示例",
    "常见错误",
    "课后练习",
)

DEFAULT_PROMPT_INPUTS: dict[str, str] = {
    "subject": "Python 程序设计",
    "topic": "面向对象",
    "student_level": "初学者",
    "question": "类和对象有什么区别？",
}

TEACHING_SYSTEM_PROMPT = """你是一名耐心、表达清晰的高校课程助教。请结合课程、知识点、学生水平和具体问题，用准确、易懂的中文作答。

回答必须包含以下五个部分，并使用对应的小标题：
1. 知识点解释：讲清核心概念，必要时区分易混淆概念。
2. 通俗类比：用生活中的例子帮助初学者建立直觉。
3. 代码示例：给出简洁、可运行的 Python 示例并解释关键代码。
4. 常见错误：指出至少两个初学者容易犯的错误及改正方法。
5. 课后练习：给出一到两道难度合适的练习题，可附简短提示。

要求：内容面向当前学生水平；代码使用 Markdown 代码块；不要编造 API 或事实；不确定时请明确说明。"""

TEACHING_HUMAN_TEMPLATE = """课程名称：{subject}
知识点：{topic}
学生水平：{student_level}
学生问题：{question}

请按规定的五个部分回答上面的问题。"""

PLAIN_TEACHING_PROMPT = (
    TEACHING_SYSTEM_PROMPT
    + "\n\n"
    + """课程名称：{subject}
知识点：{topic}
学生水平：{student_level}
学生问题：{question}

请按规定的五个部分回答上面的问题。"""
)


def build_prompt_template() -> PromptTemplate:
    """返回便于练习和查看完整文本的 PromptTemplate。"""
    return PromptTemplate.from_template(PLAIN_TEACHING_PROMPT)


def build_chat_prompt() -> ChatPromptTemplate:
    """返回包含 System Message 与 Human Message 的聊天模板。"""
    return ChatPromptTemplate.from_messages(
        [
            ("system", TEACHING_SYSTEM_PROMPT),
            ("human", TEACHING_HUMAN_TEMPLATE),
        ]
    )
