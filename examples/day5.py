"""列出 MCP 工具、指定调用，或由模型自动选择。"""
import argparse
import asyncio
import json

from mcp_service.agent import run_agent
from mcp_service.client import call, connect
from runtime_errors import hint


async def main():
    cli = argparse.ArgumentParser()
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--agent", metavar="请求")
    group.add_argument("--call", nargs=2, metavar=("工具名", "JSON"))
    args = cli.parse_args()
    failure = None
    async with connect() as session:
        try:
            if args.agent:
                data = await run_agent(session, args.agent)
            elif args.call:
                name, raw = args.call
                params = json.loads(raw)
                if not isinstance(params, dict):
                    raise ValueError("参数必须是 JSON 对象。")
                data = await call(session, name, params)
            else:
                data = {t.name: {"说明": t.description, "参数": t.inputSchema}
                        for t in (await session.list_tools()).tools}
            print(json.dumps(data, ensure_ascii=False, indent=2))
        except ValueError as error:
            failure = hint(error)
    if failure:
        cli.exit(1, f"{failure}\n")


if __name__ == "__main__":
    from runtime_errors import run_cli
    run_cli(lambda: asyncio.run(main()))
