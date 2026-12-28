"""受限工具注册表：白名单、参数校验、轮次上限、去重缓存与超时控制。"""
from __future__ import annotations

import asyncio
import json
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from pydantic import BaseModel, ConfigDict, ValidationError

from runtime_errors import UserError, hint


class ToolError(Exception):
    """可直接反馈给模型和用户边界的工具错误。"""


@dataclass
class ToolResult:
    content: str
    summary: str = ""
    files: list[dict] = field(default_factory=list)
    refs: list[dict] = field(default_factory=list)
    payload: dict = field(default_factory=dict)
    tool: str = ""


@dataclass
class ToolSpec:
    name: str
    description: str
    args_model: type[BaseModel]
    handler: Callable[[BaseModel, Callable[[str], Awaitable[None]] | None], Awaitable[ToolResult]]
    timeout: float = 30.0
    max_calls: int = 6
    source: str = "builtin"


def validation_message(exc: ValidationError) -> str:
    parts = []
    for item in exc.errors()[:4]:
        location = ".".join(str(part) for part in item.get("loc", ())) or "参数"
        message = str(item.get("msg", "格式无效"))
        parts.append(f"{location}：{message}")
    return "；".join(parts) or "参数格式无效"


class ToolRegistry:
    def __init__(self, *, max_total_calls: int = 12, max_steps: int = 18,
                 stop_event: asyncio.Event | None = None):
        self.tools: dict[str, ToolSpec] = {}
        self.max_total_calls = max_total_calls
        self.max_steps = max_steps
        self.stop_event = stop_event
        self.total_calls = 0
        self.calls_by_name: Counter[str] = Counter()
        self.executed: dict[tuple[str, str], ToolResult] = {}

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self.tools:
            raise ValueError(f"工具重复注册：{spec.name}")
        self.tools[spec.name] = spec

    def names(self) -> list[str]:
        return list(self.tools)

    def schemas(self) -> list[dict]:
        return [
            {
                "type": "function",
                "function": {
                    "name": spec.name,
                    "description": spec.description,
                    "parameters": spec.args_model.model_json_schema(),
                },
            }
            for spec in self.tools.values()
        ]

    def _check_stop(self) -> None:
        if self.stop_event is not None and self.stop_event.is_set():
            raise ToolError("已停止生成。")

    async def execute(self, name: str, arguments: Any,
                      progress: Callable[[str], Awaitable[None]] | None = None) -> ToolResult:
        self._check_stop()
        spec = self.tools.get(name)
        if spec is None:
            raise ToolError(f"工具未注册或不在白名单中：{name}")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            raise ToolError("工具参数必须是 JSON 对象。")
        model = spec.args_model
        try:
            validated = model.model_validate(arguments)
        except ValidationError as exc:
            raise ToolError(f"参数校验失败：{validation_message(exc)}") from None
        canonical = json.dumps(validated.model_dump(mode="json"), ensure_ascii=False, sort_keys=True)
        key = (name, canonical)
        if key in self.executed:
            if progress:
                await progress(f"复用本轮已执行结果 · {name}")
            return self.executed[key]
        if self.total_calls >= self.max_total_calls:
            raise ToolError(f"本轮工具调用次数已达上限（{self.max_total_calls} 次），请缩小任务范围。")
        if self.calls_by_name[name] >= spec.max_calls:
            raise ToolError(f"工具 {name} 本轮调用次数已达上限（{spec.max_calls} 次）。")
        self.total_calls += 1
        self.calls_by_name[name] += 1

        async def runner() -> ToolResult:
            result = await spec.handler(validated, progress)
            if not isinstance(result, ToolResult):
                raise ToolError("工具返回值格式无效。")
            result.tool = name
            if self.stop_event is not None and self.stop_event.is_set():
                raise ToolError("已停止生成。")
            return result

        try:
            result = await asyncio.wait_for(runner(), timeout=spec.timeout)
        except asyncio.TimeoutError:
            raise ToolError(f"工具 {name} 执行超时（{spec.timeout:g} 秒），已停止等待。") from None
        except asyncio.CancelledError:
            raise
        except ToolError:
            raise
        except UserError as exc:
            raise ToolError(str(exc)) from None
        except Exception as exc:
            raise ToolError(hint(exc)) from None
        self.executed[key] = result
        return result


class StrictArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
