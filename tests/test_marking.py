import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from openpyxl import load_workbook
from agent.context import AgentContext
from agent.runtime import run_turn
from artifact_store import ArtifactStore
from runtime_errors import UserError


@pytest.fixture
def ctx(tmp_path):
    return AgentContext(SimpleNamespace(openai_model="test"), ArtifactStore(tmp_path),
                        "", "", "chat", [], model_factory=lambda: pytest.fail("unexpected model call"))


def mark(ctx, files, question="/mark"):
    ids = [ctx.artifacts.save_bytes(text.encode(), name, "txt", chat="chat",
                                   role="upload", text=text)["id"] for name, text in files]
    result = asyncio.run(run_turn(ctx, question=question, attachments=ids))
    assert result["command"] == "mark"
    return load_workbook(ctx.artifacts.path_for(result["files"][-1]["id"]))


def test_batch(ctx):
    book = mark(ctx, [("甲.txt", "1|CA\n2|错"), ("参考答案.txt", "1|4|AC\n2|2|对"),
                      ("乙.txt", "2|√")], "请帮我批改试卷")
    assert list(book.worksheets[0].values)[1:] == [
        ("甲.txt", 4, 6, 1, 0, 0), ("乙.txt", 2, 6, 0, 1, 1)]
    assert book.worksheets[1]["G4"].value is None


def test_subjective_review(ctx):
    model = SimpleNamespace(ainvoke=AsyncMock(side_effect=[
        SimpleNamespace(content=json.dumps([dict(id=str(i),kind="主观",points=5,key="要点") for i in range(1,4)])),
        SimpleNamespace(content=json.dumps([dict(id="1",answer="=1+1",score=3,reason="缺步骤"),
                                            dict(id="2",answer="无",score=9,reason="越界"),
                                            dict(id="3",answer="虚构",score=5,reason="无")])),
    ]))
    ctx.model_factory = lambda: model
    book = mark(ctx, [("甲.txt", "1 =1+1 2 无")], "/mark 参考答案：每题5分，详述要点")
    assert list(book.worksheets[0].values)[1][1:] == (3, 15, 1, 3, 2)
    assert book.worksheets[1]["F2"].data_type == "s"
    assert book.worksheets[1]["I2"].value == "缺步骤"


def test_missing_key(ctx):
    with pytest.raises(UserError, match="参考答案"):
        mark(ctx, [("答卷.txt", "1|A")])


def test_disabled(ctx):
    ctx.disabled_tools.add("grade_exam")
    with pytest.raises(UserError, match="停用"):
        mark(ctx, [])


def test_duplicate(ctx):
    with pytest.raises(UserError, match="重复"):
        mark(ctx, [("参考答案.txt", "1|5|A"), ("学生.txt","1|A\n1|B")])
