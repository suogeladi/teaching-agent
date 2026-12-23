import asyncio
from contextlib import asynccontextmanager

from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from generator import pipeline
from generator.word import export


def test_document_pipeline(monkeypatch, tmp_path):
    queries = []
    @asynccontextmanager
    async def local_session():
        yield None

    async def lookup(*args):
        queries.append(args[-1]["question"])
        return {"chunks": [{"source": "a.md", "page": 1, "start_index": 0, "text": "资料"}]}

    responses = iter([
        '{"intro":"导入","chapters":["甲","乙"],"summary":"复习"}',
        *['{"explanation":"概念","example":"示例","activity":"互动","setup":"初值为零。",'
          '"question":"问题","answer":"答案","sources":[%d]}' % i for i in (1, 2)],
    ])
    monkeypatch.setattr(pipeline, "connect", local_session)
    monkeypatch.setattr(pipeline, "call", lookup)
    monkeypatch.setattr(pipeline, "create_chat_model", lambda _: RunnableLambda(
        lambda _messages, **kwargs: AIMessage(content=next(responses))))
    web = [{"title": "示例文档", "url": "https://example.org", "text": "乙"}]
    cache = tmp_path / "checkpoints"
    result = asyncio.run(pipeline.build("主题", 2, web, cache))
    assert queries == ["主题", "主题 甲", "主题 乙"]
    assert asyncio.run(pipeline.build("主题", 2, web, cache)) == result
    assert set(result) == {"讲义", "教案", "试卷"}
    assert result["试卷"].split("## 参考答案")[0].count("初值为零") == 2
    assert "乙 [2]" in result["讲义"]
    target = tmp_path / "demo.docx"
    export(result["讲义"] + "\n|甲|乙|\n|---|---|\n|1|2|\n\n1. 检查\n", target)
    doc = Document(target)
    assert doc.tables[0].cell(1, 1).text == "2"
    assert doc.paragraphs[-1].style.name == "List Number"
    assert any(rel.reltype == RT.HYPERLINK for rel in doc.part.rels.values())
