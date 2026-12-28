"""一次 Agent 回合的依赖、进度、停止与文件上下文。"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable

from artifact_store import ArtifactStore
from config import Settings
from llm import create_chat_model
from mcp_service.client import call as default_mcp_call
from mcp_service.client import connect as default_mcp_connect
from runtime_errors import UserError

Send = Callable[[dict], Awaitable[None]]


@dataclass
class AgentContext:
    settings: Settings
    artifacts: ArtifactStore
    base: str
    space: str
    chat: str
    history: list[dict]
    stop_event: asyncio.Event = field(default_factory=asyncio.Event)
    allowed_files: set[str] = field(default_factory=set)
    connect: Callable = default_mcp_connect
    mcp_call: Callable = default_mcp_call
    model_factory: Callable[[], Any] | None = None
    save_doc: Callable[[str, str, str, list[str]], str | None] | None = None
    send: Send | None = None
    question: str = ""
    strict_requested: bool = False
    space_name: str = ""
    refs: list[dict] = field(default_factory=list)
    files: list[dict] = field(default_factory=list)
    request_id: str = ""
    reference_items: list[dict] = field(default_factory=list)
    attachments: list[dict] = field(default_factory=list)
    extra_chunks: list[dict] = field(default_factory=list)
    skills: dict[str, dict] = field(default_factory=dict)
    skill_instructions: str = ""
    disabled_tools: set[str] = field(default_factory=set)

    def require_tool(self, name: str):
        if name in self.disabled_tools:
            raise UserError(f"插件 {name} 已停用，请在工具中心启用后重试。")

    def make_model(self):
        if self.model_factory is not None:
            return self.model_factory()
        return create_chat_model(self.settings, follow_redirects=False)

    def check_stop(self) -> None:
        if self.stop_event.is_set():
            raise UserError("已停止生成。")

    async def report(self, message: str) -> None:
        self.check_stop()
        if self.send is not None:
            await self.send({"stage": message})

    def add_refs(self, chunks: list[dict]) -> None:
        seen = {(r.get("source"), r.get("page"), r.get("start_index")) for r in self.refs}
        for chunk in chunks:
            key = (chunk.get("source"), chunk.get("page"), chunk.get("start_index"))
            if key not in seen:
                self.refs.append(chunk)
                seen.add(key)

    def add_file(self, info: dict) -> None:
        if not any(item.get("id") == info.get("id") for item in self.files):
            self.files.append(info)
