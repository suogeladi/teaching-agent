"""运行方式：python -m examples.day2"""

import json
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from langchain_core.messages import HumanMessage, ToolMessage
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from config import load_settings
from llm import create_chat_model

LOG = Path(__file__).resolve().parents[1] / "logs" / "tool_call.log"


class Scores(BaseModel, extra="forbid"):
    usual: float = Field(ge=0, le=100, description="平时成绩")
    final: float = Field(ge=0, le=100, description="期末成绩")


@tool(args_schema=Scores)
def calculate_grade(usual: float, final: float) -> float:
    """计算总成绩，平时占30%，期末占70%，四舍五入保留两位小数。"""
    total = (Decimal(str(usual)) * 3 + Decimal(str(final)) * 7) / 10
    return float(total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


class GradeReport(BaseModel, extra="forbid"):
    total: float = Field(ge=0, le=100)
    explanation: str = Field(min_length=1)


parser = PydanticOutputParser(pydantic_object=GradeReport)


def run(question: str) -> GradeReport:
    model = create_chat_model(load_settings())
    request = HumanMessage(content=f"请调用 calculate_grade 一次计算总成绩。{question}")
    reply = model.bind_tools([calculate_grade]).invoke([request])
    if reply.invalid_tool_calls or len(reply.tool_calls) != 1:
        raise ValueError("模型未返回单个有效的工具调用。")
    call = reply.tool_calls[0]
    if call["name"] != calculate_grade.name or not call.get("id"):
        raise ValueError("工具名称或调用 ID 无效。")

    scores = Scores.model_validate(call["args"])
    total = calculate_grade.invoke(scores.model_dump())
    entry = {
        "time": datetime.now().astimezone().isoformat(timespec="seconds"),
        "tool": call["name"], "args": scores.model_dump(), "result": total,
    }
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("a", encoding="utf-8") as log:
        print(json.dumps(entry), file=log)

    # 用同一调用 ID 回传结果，再让模型按固定结构解释成绩。
    result = ToolMessage(content=str(total), tool_call_id=call["id"])
    instruction = HumanMessage(content=(
        "使用工具返回的总成绩，说明平时占30%、期末占70%的加权计算。仅输出 JSON。\n"
        + parser.get_format_instructions()
    ))
    report = (model | parser).invoke([request, reply, result, instruction])
    if report.total != total:
        raise ValueError("模型给出的总分与工具结果不一致。")
    # 模型可能把加权成绩误称为普通平均分，展示时以实际计算公式为准。
    report.explanation = (
        f"平时 {scores.usual:g} × 30% + 期末 {scores.final:g} × 70% ≈ {total:.2f} 分"
    )
    return report


if __name__ == "__main__":
    from runtime_errors import run_cli
    run_cli(lambda: print(run("平时成绩85分，期末成绩90分。").model_dump_json(indent=2)))
