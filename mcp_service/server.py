"""标准输出专用于 MCP 协议。"""
import os
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from config import load_settings
from examples.day2 import calculate_grade as grade_tool
from examples.day4 import DEFAULT, answer, retrieve, select

server = FastMCP("teaching-agent", log_level="WARNING")
Score = Annotated[float, Field(ge=0, le=100)]
Question = Annotated[str, Field(min_length=1, max_length=1000)]


@server.tool()
def calculate_grade(usual: Score, final: Score) -> dict[str, float]:
    """计算总成绩，usual 是平时成绩，final 是期末成绩，权重分别为 30% 和 70%。"""
    return {"total": grade_tool.invoke({"usual": usual, "final": final})}


def lookup(question):
    if not question.strip():
        raise ValueError("问题不能为空")
    settings = load_settings()
    collection = os.getenv("TEACHING_COLLECTION") or DEFAULT
    hits = retrieve(settings, collection, [question])[0]
    return settings, hits


@server.tool()
def search_knowledge(question: Question) -> dict[str, list[dict]]:
    """查找课程资料原文及来源，适合搜索课件，不生成回答。"""
    _, hits = lookup(question)
    return {"chunks": [dict(h["entity"], score=float(h["distance"]))
                       for h in select(question, hits)]}


@server.tool()
def ask_knowledge(question: Question) -> dict[str, str]:
    """根据课程知识库回答学习问题，解释知识点或比较概念。"""
    settings, hits = lookup(question)
    return {"answer": answer(settings, question, hits)}


if __name__ == "__main__":
    server.run(transport="stdio")
