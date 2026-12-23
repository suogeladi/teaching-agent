from config import load_settings
from llm import create_chat_model
from mcp_service.client import call


async def run_agent(session, request):
    """模型只选择工具与参数，直接展示服务结果，避免二次生成改写数值。"""
    tools = (await session.list_tools()).tools
    schemas = [{"type": "function", "function": {
        "name": t.name, "description": t.description, "parameters": t.inputSchema
    }} for t in tools]
    model = create_chat_model(load_settings()).bind_tools(schemas)
    reply = await model.ainvoke([
        ("system", "请选择一个合适的工具。缺少必要信息时不要猜测参数。"),
        ("human", request),
    ])
    if reply.invalid_tool_calls or len(reply.tool_calls) != 1:
        raise ValueError("请提供一个明确的任务和完整参数。")
    choice = reply.tool_calls[0]
    if choice["name"] not in {t.name for t in tools}:
        raise ValueError("工具未注册。")
    return {"tool": choice["name"],
            "result": await call(session, choice["name"], choice["args"])}
