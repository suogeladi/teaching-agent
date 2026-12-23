import asyncio

import pytest

from examples.day6 import route
from mcp_service.client import call, connect


def test_routes():
    for task, expected in [("生成讲义", "lecture"), ("提取知识点", "key-points"),
                           ("生成试卷", "exam")]:
        assert route(task)["name"] == expected
    for task in ["聊天", "生成讲义和试卷"]:
        with pytest.raises(ValueError):
            route(task)


def test_local_mcp():
    async def check():
        async with connect() as session:
            assert {t.name for t in (await session.list_tools()).tools} == {
                "calculate_grade", "search_knowledge", "ask_knowledge"
            }
            result = await call(session, "calculate_grade", {"usual": 85, "final": 90})
            assert result == {"total": 88.5}
            with pytest.raises(ValueError):
                await call(session, "calculate_grade", {"usual": -1, "final": 90})

    asyncio.run(check())
