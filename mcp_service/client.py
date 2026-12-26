import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from runtime_errors import UserError


@asynccontextmanager
async def connect(collection=None):
    keys = ("OPENAI_API_KEY", "OPENAI_MODEL", "OPENAI_BASE_URL", "OPENAI_EMBEDDING_MODEL",
            "MILVUS_URI", "MILVUS_TOKEN", "TEACHING_COLLECTION", "LLM_TIMEOUT", "LLM_TEMPERATURE")
    env = {k: os.environ[k] for k in keys if k in os.environ}
    if collection:
        env["TEACHING_COLLECTION"] = collection
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "mcp_service.server"],
        cwd=str(Path(__file__).resolve().parents[1]),
        env={**env, "PYTHONIOENCODING": "utf-8"},
    )
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()
            yield session


async def call(session, name, arguments):
    result = await session.call_tool(name, arguments)
    if result.isError:
        raise UserError(f"{name} 调用失败，请检查参数范围、知识库和服务配置。")
    if result.structuredContent is None:
        raise UserError("服务未返回结构化数据。")
    return result.structuredContent
