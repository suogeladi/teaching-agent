"""v0.4.0 统一 Agent、模拟工具循环、文件持久化与快捷命令验证。"""
from __future__ import annotations

import asyncio
import importlib
import json
import shutil
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.runnables import RunnableLambda
from openpyxl import Workbook, load_workbook

import config
from artifact_store import ArtifactStore
from config import Settings
from generator.validation import validate_docx, validate_pdf, validate_pptx, validate_xlsx
from runtime_errors import UserError


@pytest.fixture
def tmp_path():
    folder = Path(".pytest-tmp-v040") / uuid4().hex
    folder.mkdir(parents=True, exist_ok=True)
    try:
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


class FakeMCP:
    def __init__(self, chunks=None):
        self.chunks = list(chunks if chunks is not None else [{
            "source": "python.md", "page": 1, "start_index": 0,
            "text": "Python 列表支持 append 和 extend，append 在末尾追加元素。", "score": 0.9,
        }])
        self.calls = []
        self.list_count = 0
        self.bases = []

    @asynccontextmanager
    async def connect(self, collection=None):
        self.bases.append(collection)
        mcp = self

        class Session:
            async def list_tools(self):
                mcp.list_count += 1
                tools = [
                    SimpleNamespace(name="calculate_grade", description="计算加权成绩"),
                    SimpleNamespace(name="search_knowledge", description="检索课程资料"),
                    SimpleNamespace(name="ask_knowledge", description="知识问答"),
                    SimpleNamespace(name="dangerous_tool", description="未注册工具"),
                ]
                return SimpleNamespace(tools=tools)

        yield Session()

    async def call(self, session, name, arguments):
        self.calls.append((name, dict(arguments)))
        if name == "search_knowledge":
            return {"chunks": list(self.chunks)}
        if name == "ask_knowledge":
            return {"answer": "知识问答结果"}
        if name == "calculate_grade":
            usual = float(arguments["usual"])
            final = float(arguments["final"])
            return {"total": round(usual * 0.3 + final * 0.7, 2)}
        raise UserError("工具未注册")


class FakeStreamBound:
    def __init__(self, model):
        self.model = model

    async def astream(self, messages):
        self.model.messages = messages
        item = self.model.next()
        if isinstance(item, Exception):
            raise item
        if isinstance(item, str):
            item = {"content": item}
        if not isinstance(item, dict):
            raise AssertionError("fake response 类型无效")
        content = item.get("content") or ""
        if content:
            for i in range(0, len(content), 8):
                yield AIMessageChunk(content=content[i:i + 8])
        calls = item.get("tool_calls") or []
        if calls:
            chunks = []
            for index, call in enumerate(calls):
                chunks.append({
                    "name": call["name"],
                    "args": json.dumps(call["args"], ensure_ascii=False),
                    "id": call.get("id") or f"call_{self.model.index}_{index}",
                    "index": index,
                })
            yield AIMessageChunk(content="", tool_call_chunks=chunks)

    async def ainvoke(self, messages):
        item = self.model.next()
        if isinstance(item, Exception):
            raise item
        if isinstance(item, str):
            return AIMessage(content=item)
        calls = [dict(call, type="tool_call", id=call.get("id") or f"call_{self.model.index}")
                 for call in item.get("tool_calls", [])]
        return AIMessage(content=item.get("content", ""), tool_calls=calls)


class FakeModel:
    def __init__(self, responses):
        self.responses = list(responses)
        self.index = 0
        self.bind_tools_schemas = []
        self.calls = 0

    def next(self):
        if self.index >= len(self.responses):
            raise AssertionError("fake 模型响应已用尽")
        item = self.responses[self.index]
        self.index += 1
        self.calls += 1
        return item

    def bind_tools(self, tools):
        self.bind_tools_schemas = tools
        return FakeStreamBound(self)

    def bind(self, **kwargs):
        return RunnableLambda(lambda messages, **kw: self._invoke_ai(messages))

    def _invoke_ai(self, messages):
        item = self.next()
        if isinstance(item, Exception):
            raise item
        if isinstance(item, str):
            return AIMessage(content=item)
        calls = [dict(call, type="tool_call", id=call.get("id") or f"call_{self.index}")
                 for call in item.get("tool_calls", [])]
        return AIMessage(content=item.get("content", ""), tool_calls=calls)

    async def ainvoke(self, messages):
        return self._invoke_ai(messages)

    async def astream(self, messages):
        item = self.next()
        if isinstance(item, Exception):
            raise item
        if isinstance(item, dict):
            item = item.get("content", "")
        if not isinstance(item, str):
            raise AssertionError("fake 文本响应无效")
        for i in range(0, len(item), 8):
            yield AIMessageChunk(content=item[i:i + 8])


def _settings() -> Settings:
    return Settings(
        openai_api_key="test-key-not-real",
        openai_base_url="http://127.0.0.1:9/v1",
        openai_model="fake-model",
        openai_embedding_model="embed-model",
        llm_temperature=0.1,
        llm_timeout=5.0,
        milvus_uri="http://127.0.0.1:19530",
        milvus_token=None,
    )


def _plan(pages: int = 15) -> str:
    slides = [{"layout": "cover", "title": "Python 列表", "subtitle": "教学课件"}]
    for i in range(1, pages - 1):
        layout = "content"
        if i == 1:
            layout = "section"
        if i == 5:
            layout = "case"
        if i == 10:
            layout = "exercise"
        slides.append({
            "layout": layout, "title": f"第 {i} 节",
            "bullets": ["列表支持 append 和 extend", "索引从 0 开始", "注意原地修改与返回值"],
        })
    slides.append({"layout": "summary", "title": "总结", "bullets": ["复习列表操作", "完成练习"]})
    return json.dumps({"title": "Python 列表", "subtitle": "教学课件", "slides": slides},
                      ensure_ascii=False)


def lesson_response(n):
    return json.dumps(dict(learners="初学者", goals="掌握列表", focus="append", difficulty="extend",
        stages=[dict(title=f"实验{i}", teacher="演示", student="操作", assessment="检查", sources=[1])
                for i in range(n)], board="列表操作", homework="举例"), ensure_ascii=False)


def exam_response(kind, n, start=0):
    return json.dumps({"questions": [
        dict(stem=f"{kind}示例{i}" + ("____" if kind == "填空" else ""),
             options=["甲","乙","丙","丁"] if kind=="单选" else [],
             answer={"单选":"B","判断":"正确"}.get(kind,"示例答案"), explanation="解析内容", sources=[1])
        for i in range(start, start+n)]}, ensure_ascii=False)


def _tool_call(name: str, args: dict, call_id: str = "call_1"):
    return {"tool_calls": [{"name": name, "args": args, "id": call_id}]}


def _patch_workbench(monkeypatch, tmp_path, fake_model, fake_mcp):
    root = tmp_path / "root"
    (root / "web" / "dist").mkdir(parents=True)
    (root / "outputs").mkdir()
    store = tmp_path / "store"
    monkeypatch.setenv("TEACHING_STORE_DIR", str(store))
    monkeypatch.setattr(config, "PROJECT_ROOT", root)
    baseline = _settings()
    monkeypatch.setattr(config, "load_settings", lambda *a, **k: baseline)
    import agent.context as agent_context
    monkeypatch.setattr(agent_context, "create_chat_model",
                        lambda settings, follow_redirects=False: fake_model)
    sys.modules.pop("workbench", None)
    workbench = importlib.import_module("workbench")
    monkeypatch.setattr(workbench, "connect", fake_mcp.connect)
    monkeypatch.setattr(workbench, "call", fake_mcp.call)
    from fastapi.testclient import TestClient
    client = TestClient(workbench.app, base_url="http://127.0.0.1:8000")
    return workbench, client, store, root


def _chat(client, payload):
    events = []
    with client.stream("POST", "/api/chat", headers={"X-Teaching": "local"}, json=payload) as response:
        assert response.status_code == 200
        for line in response.iter_lines():
            if line.strip():
                events.append(json.loads(line))
    return events


def _result(events):
    results = [event["result"] for event in events if "result" in event]
    errors = [event["error"] for event in events if "error" in event]
    return results[0] if results else None, errors


def _download(client, file_id):
    response = client.get(f"/api/files/{file_id}/download")
    assert response.status_code == 200
    return response.content


def test_sync_vectors_and_semantic_sources_in_chat(monkeypatch, tmp_path):
    mcp = FakeMCP([dict(source="讲义", text="死锁", retrieval="semantic", semantic_score=0.78)])
    app, client, _, _ = _patch_workbench(monkeypatch, tmp_path, FakeModel([]), mcp)
    summary = {"total": 3, "updated": 1, "removed": 0}
    monkeypatch.setattr(app, "milvus", lambda: SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(app.course_vectors, "sync", lambda _: summary)
    assert client.post("/api/courses/sync-vectors").status_code == 403
    assert client.post("/api/courses/sync-vectors", headers={"X-Teaching": "local"}).json() == summary
    monkeypatch.delenv("TEACHING_COLLECTION", raising=False)
    key, errors = _result(_chat(client, {"question": "/search 双方互相等待"}))
    assert key and not errors and mcp.bases == ["builtin_courses"]
    ref, = client.get("/api/item/" + key).json()["content"][0]["refs"]
    assert ref["retrieval"] == "semantic" and ref["semantic_score"] == 0.78


def test_personal_skills_and_selection(monkeypatch, tmp_path):
    model = FakeModel(["已启发", "已手选", "普通回答"])
    _, client, store, _ = _patch_workbench(monkeypatch, tmp_path, model, FakeMCP())
    client.headers["X-Teaching"] = "local"
    skill = dict(name="启发式", description="课堂引导", triggers="给提示，试卷", body="先询问思路")
    assert client.post("/api/skills", json=skill).is_success
    assert not client.post("/api/skills", json=skill).is_success
    assert not client.post("/api/skills", json={**skill, "name": "../escape"}).is_success
    assert not client.delete("/api/skills/exam").is_success
    path = store / "skills" / "启发式" / "SKILL.md"
    assert "先询问思路" in path.read_text(encoding="utf-8")
    assert client.put("/api/skills/启发式", json={**skill, "body": "每次只问一个问题"}).is_success
    events = _chat(client, {"question": "这张试卷请给提示"})
    assert events[0]["skill"] == "启发式"
    assert "每次只问一个问题" in model.messages[-1].content
    question = "/skill lecture 给提示"
    chat_id, errors = _result(_chat(client, {"question": question}))
    assert not errors
    turn = client.get(f"/api/item/{chat_id}").json()["content"][-1]
    assert turn["question"] == question and turn["skill"] == "lecture"
    assert "每次只问一个问题" not in model.messages[-1].content
    assert client.put("/api/extensions/skill/启发式", json={"enabled": False}).is_success
    assert _result(_chat(client, {"question": "/skill 启发式 你好"}))[1]
    assert _result(_chat(client, {"question": "给提示"}))[0]
    assert model.messages[-1].content == "给提示"
    assert client.delete("/api/skills/启发式").is_success and not path.exists()


def test_disabled_plugins_block_shortcuts_and_tool_calls(monkeypatch, tmp_path):
    model, mcp = FakeModel(["你好"]), FakeMCP()
    _, client, _, _ = _patch_workbench(monkeypatch, tmp_path, model, mcp)
    client.headers["X-Teaching"] = "local"
    for name in ("calculate_grade", "search_knowledge", "generate_ppt"):
        assert client.put("/api/extensions/plugin/" + name, json={"enabled": False}).is_success
    assert not client.post("/api/tool/calculate_grade", json={"usual": 50, "final": 80}).is_success
    for question in ("/grade 50 80", "/search Python", "/knowledge 列表", "/ppt 列表"):
        assert "停用" in _result(_chat(client, {"question": question}))[1][0]
    assert _result(_chat(client, {"question": "你好"}))[0]
    names = {tool["function"]["name"] for tool in model.bind_tools_schemas}
    assert names == {"ask_knowledge", "generate_word", "generate_excel", "generate_pdf"}
    assert not mcp.calls
    assert client.put("/api/extensions/plugin/calculate_grade", json={"enabled": True}).is_success
    assert _result(_chat(client, {"question": "/grade 50 80"}))[0]


def test_normal_chat_answers_directly_without_tool_calls(monkeypatch, tmp_path):
    fake_mcp = FakeMCP()
    fake_model = FakeModel([{"content": "面向对象是把数据和操作封装在对象中。"}])
    workbench, client, store, _ = _patch_workbench(monkeypatch, tmp_path, fake_model, fake_mcp)
    events = _chat(client, {"question": "什么是面向对象？", "base": "builtin_courses"})
    chat_id, errors = _result(events)
    assert not errors and chat_id
    assert fake_mcp.calls == []
    assert fake_model.index == 1
    saved = client.get(f"/api/item/{chat_id}").json()["content"][-1]
    assert "面向对象" in saved["text"]
    assert saved["refs"] == [] and saved["files"] == []
    assert workbench.artifacts.list_files() == []


def test_textbook_answer_cites_sources_and_no_hit_is_explicit(monkeypatch, tmp_path):
    fake_mcp = FakeMCP()
    fake_model = FakeModel([{"content": "append 用于在列表末尾追加元素 [1]。"}])
    workbench, client, store, _ = _patch_workbench(monkeypatch, tmp_path, fake_model, fake_mcp)
    events = _chat(client, {"question": "根据教材说明 append 的作用", "base": "builtin_courses"})
    chat_id, errors = _result(events)
    assert not errors and chat_id
    assert fake_mcp.calls and fake_mcp.calls[0][0] == "search_knowledge"
    assert any(event.get("refs") for event in events)
    saved = client.get(f"/api/item/{chat_id}").json()["content"][-1]
    assert saved["refs"][0]["source"] == "python.md"
    assert "[1]" in saved["text"]

    fake_mcp.chunks = []
    used = fake_model.index
    events = _chat(client, {"question": "根据教材说明量子纠缠", "base": "builtin_courses"})
    chat2, errors = _result(events)
    assert not errors and chat2
    saved2 = client.get(f"/api/item/{chat2}").json()["content"][-1]
    assert "未找到" in saved2["text"] or "不足" in saved2["text"]
    assert saved2["refs"] == []
    assert fake_model.index == used


def test_long_attachment_keyword_and_followup_page(monkeypatch, tmp_path):
    model = FakeModel(["海棠", "白桦"])
    app, client, _, _ = _patch_workbench(monkeypatch, tmp_path, model, FakeMCP())
    pages = ["普通练习。" * 520] * 100
    pages[83] = "课程暗号是海棠。"
    pages[91] = "代号是白桦。"
    client.headers["X-Teaching"] = "local"
    response = client.post("/api/attach", files={"file": ("lesson.txt", "\f".join(pages).encode())})
    fid = response.json()["id"]
    assert len(app.artifacts.require(fid)["text"]) > 200000
    key, errors = _result(_chat(client, {"question": "课程暗号是什么？", "attachments": [fid]}))
    assert key and not errors and "海棠" in model.messages[0].content
    assert client.get("/api/item/" + key).json()["content"][0]["refs"][0]["page"] == 84
    assert _result(_chat(client, {"question": "第92页呢？", "chat": key}))[0]
    assert "白桦" in model.messages[0].content and "海棠" not in model.messages[0].content
    assert _result(_chat(client, {"question": "第101页呢？", "chat": key}))[1]
    key, errors = _result(_chat(client, {"question": "/search 陨石", "chat": key, "attachments": [fid]}))
    assert key and not errors
    turn = client.get("/api/item/" + key).json()["content"][-1]
    assert not turn["refs"] and "未检索到" in turn["text"]


def test_lesson_uses_attachment_without_default_base(monkeypatch, tmp_path):
    mcp = FakeMCP()
    _, client, _, _ = _patch_workbench(monkeypatch, tmp_path, FakeModel([lesson_response(4)]), mcp)
    client.headers["X-Teaching"] = "local"
    upload = client.post("/api/attach", files={"file": ("list.txt", b"Python list: append, extend")})
    key, errors = _result(_chat(client, {"question": "/lesson Python 列表", "attachments": [upload.json()["id"]]}))
    assert key and not errors and not mcp.calls
    turn, = client.get("/api/item/" + key).json()["content"]
    assert turn["refs"][0]["source"] == "list.txt" and turn["files"][-1]["ext"] == "docx"


def test_ocr_images_and_scanned_pdf(monkeypatch, tmp_path):
    from PIL import Image, ImageDraw, ImageFont
    from pypdf import PdfWriter
    from examples.day3 import load_file
    app, client, _, _ = _patch_workbench(monkeypatch, tmp_path, FakeModel([]), FakeMCP())
    client.headers["X-Teaching"] = "local"
    image = Image.new("RGB", (720, 180), "white")
    ImageDraw.Draw(image).text((50, 45), "Course 2026", font=ImageFont.load_default(size=64), fill="black")
    for ext in ("jpg", "png"):
        path = tmp_path / ("course." + ext)
        image.save(path)
        result = client.post("/api/attach", files={"file": (path.name, path.read_bytes())})
        assert "2026" in app.artifacts.require(result.json()["id"])["text"]
    assert not client.post("/api/attach", files={"file": ("fake.png", b"not an image")}).is_success
    scan = tmp_path / "scan.pdf"
    image.save(scan)
    writer = PdfWriter()
    for _ in range(80):
        writer.add_blank_page(width=200, height=200)
    writer.append(scan)
    book = tmp_path / "book.pdf"
    writer.write(book)
    doc, = load_file(book)
    assert doc.metadata["page"] == 81 and "2026" in doc.page_content
    upload = client.post("/api/attach", files={"file": (book.name, book.read_bytes())})
    key, errors = _result(_chat(client, {"question": "/search 第81页", "attachments": [upload.json()["id"]]}))
    assert key and not errors
    hit, = client.get("/api/item/" + key).json()["content"][0]["refs"]
    assert hit["page"] == 81 and "2026" in hit["text"]


def test_strict_answer_checks_citations_before_streaming(monkeypatch, tmp_path):
    invalid = ["缺少引用", "越界 [99]", "混合 [1][0]", "未展示 [6]", "代码 `a[1]`"]
    chunks = [dict(source=f"讲义{i}", text="列表支持添加元素") for i in range(6)]
    model = FakeModel([*invalid, "列表 `a[0]` 表示首项 [1]。"])
    _, client, _, _ = _patch_workbench(monkeypatch, tmp_path, model, FakeMCP(chunks))
    for _ in invalid:
        events = _chat(client, {"question": "根据教材解释列表"})
        key, errors = _result(events)
        assert not key and "引用" in errors[0]
        assert not any("token" in e for e in events)
    key, errors = _result(_chat(client, {"question": "根据教材解释列表"}))
    assert key and not errors
    assert len(client.get("/api/item/" + key).json()["content"][0]["refs"]) == 5


def test_knowledge_uses_selected_document_and_upload(monkeypatch, tmp_path):
    mcp = FakeMCP([])
    app, client, _, _ = _patch_workbench(monkeypatch, tmp_path, FakeModel(["青松 [1]"] * 2), mcp)
    doc = app.save("doc", "课程说明", "课程代号是青松。")
    upload = client.post("/api/attach", headers={"X-Teaching": "local"},
                         files={"file": ("notes.txt", "课程代号是青松。".encode(), "text/plain")})
    for payload in ({"question": "/knowledge 课程代号？", "references": ["doc:" + doc]},
                    {"question": "根据资料说明课程代号", "attachments": [upload.json()["id"]]}):
        key, errors = _result(_chat(client, payload))
        assert key and not errors
        turn, = client.get("/api/item/" + key).json()["content"]
        assert turn["text"] == "青松 [1]" and "青松" in turn["refs"][0]["text"]
    assert not mcp.calls


@pytest.mark.parametrize("ext", ["word", "pdf"])
def test_strict_document_cannot_bypass_sources(monkeypatch, tmp_path, ext):
    mcp = FakeMCP([])
    model = FakeModel([_tool_call("generate_" + ext, {"topic": "栈", "content": "# 无依据"}),
                       "文件已生成，点击下载"])
    app, client, _, _ = _patch_workbench(monkeypatch, tmp_path, model, mcp)
    events = _chat(client, {"question": f"根据教材生成 {ext} 文档"})
    assert any(name == "search_knowledge" for name, _ in mcp.calls)
    assert _result(events)[1] and not app.artifacts.list_files()
    assert not any("token" in e for e in events)


def test_strict_word_checks_body_before_export(monkeypatch, tmp_path):
    model = FakeModel(["# 列表\n\n错误来源 [99]", "# 列表\n\n列表支持 append [1]"])
    app, client, _, _ = _patch_workbench(monkeypatch, tmp_path, model, FakeMCP())
    payload = {"question": "/word 根据教材介绍列表"}
    assert _result(_chat(client, payload))[1] and not app.artifacts.list_files()
    key, errors = _result(_chat(client, payload))
    assert key and not errors
    turn, = client.get("/api/item/" + key).json()["content"]
    assert turn["files"][0]["ext"] == "docx" and turn["refs"][0]["source"] == "python.md"


def test_generation_requires_an_output_file(monkeypatch, tmp_path):
    model = FakeModel(["已生成教案，请点击下载。"])
    _, client, _, _ = _patch_workbench(monkeypatch, tmp_path, model, FakeMCP())
    events = _chat(client, {"question": "生成一份数据结构教案"})
    key, errors = _result(events)
    assert not key and "文件" in errors[0]
    assert not any("token" in e for e in events)


def test_how_to_question_does_not_require_a_download(monkeypatch, tmp_path):
    model = FakeModel(["先确定教学目标。"])
    _, client, _, _ = _patch_workbench(monkeypatch, tmp_path, model, FakeMCP())
    key, errors = _result(_chat(client, {"question": "教案应该怎么写？"}))
    assert key and not errors


def test_grade_rejects_invalid_input_before_calling_mcp(monkeypatch, tmp_path):
    mcp = FakeMCP()
    _, client, _, _ = _patch_workbench(monkeypatch, tmp_path, FakeModel([]), mcp)
    for scores in ("-5 90", "平时1000 期末90", "80 -5.5", "80 70 60", "80.2.5 90", "85分 101分"):
        key, errors = _result(_chat(client, {"question": "/grade " + scores}))
        assert errors and not key, scores
    assert mcp.calls == []
    key, errors = _result(_chat(client, {"question": "/grade 期末成绩 90 分，平时成绩为 85.5 分"}))
    assert key and not errors
    assert mcp.calls == [("calculate_grade", {"usual": 85.5, "final": 90})]


def test_page_count_must_be_a_complete_number():
    from agent.commands import parse_pages

    assert parse_pages("栈 15页") == 15
    for text in ("栈 115页", "栈 -15页", "栈 2.5页"):
        with pytest.raises(UserError):
            parse_pages(text)


def test_grade_command_and_natural_tool_call_return_88_5(monkeypatch, tmp_path):
    fake_mcp = FakeMCP()
    fake_model = FakeModel([
        _tool_call("calculate_grade", {"usual": 85, "final": 90}, "grade_1"),
        {"content": "平时 85 分、期末 90 分，加权总成绩 88.5 分。"},
    ])
    workbench, client, store, _ = _patch_workbench(monkeypatch, tmp_path, fake_model, fake_mcp)
    events = _chat(client, {"question": "/grade 85 90", "base": "builtin_courses"})
    chat_id, errors = _result(events)
    assert not errors and chat_id
    saved = client.get(f"/api/item/{chat_id}").json()["content"][-1]
    assert "88.5" in saved["text"]
    assert any(name == "calculate_grade" and args == {"usual": 85.0, "final": 90.0}
               for name, args in fake_mcp.calls)

    events = _chat(client, {"question": "平时 85 分，期末 90 分，计算总成绩",
                            "base": "builtin_courses"})
    chat_id2, errors = _result(events)
    assert not errors and chat_id2
    saved2 = client.get(f"/api/item/{chat_id2}").json()["content"][-1]
    assert "88.5" in saved2["text"]
    assert sum(1 for name, _ in fake_mcp.calls if name == "calculate_grade") == 2


def test_generate_word_lesson_from_textbook_and_download(monkeypatch, tmp_path):
    fake_mcp = FakeMCP()
    fake_model = FakeModel([
        _tool_call("generate_word", {"topic": "Python 列表", "kind": "教案",
                                     "level": "大学一年级", "count": 2}, "word_1"),
        lesson_response(2),
        {"content": "已根据教材生成 Python 列表教案，可在下方下载。"},
    ])
    workbench, client, store, _ = _patch_workbench(monkeypatch, tmp_path, fake_model, fake_mcp)
    events = _chat(client, {"question": "根据教材生成一份 Python 列表的教案",
                            "base": "builtin_courses"})
    chat_id, errors = _result(events)
    assert not errors and chat_id
    saved = client.get(f"/api/item/{chat_id}").json()["content"][-1]
    files = saved["files"]
    assert len(files) == 1 and files[0]["ext"] == "docx"
    assert [e["file"]["id"] for e in events if "file" in e] == [files[0]["id"]]
    data = _download(client, files[0]["id"])
    assert data.startswith(b"PK")
    target = tmp_path / "downloaded.docx"
    target.write_bytes(data)
    assert validate_docx(target)["valid"] is True
    items = client.get("/api/state").json()["items"]
    assert any(item["kind"] == "doc" and "教案" in item["name"] for item in items)


def test_pdf_uses_requested_lesson_instead_of_latest_slides(monkeypatch, tmp_path):
    import threading

    from agent.context import AgentContext
    from agent.runtime import run_turn

    store = ArtifactStore(tmp_path / "store")
    files = [store.save_bytes(b"source", name, ext)
             for name, ext in [("栈·教案.docx", "docx"), ("栈·课件.pptx", "pptx")]]
    ctx = AgentContext(_settings(), store, "builtin_courses", "", "", [{"files": files}],
                       connect=FakeMCP().connect)
    sources = []

    def capture(source, destination, work_dir):
        sources.append((source, threading.get_ident()))
        raise UserError("测试结束")

    monkeypatch.setattr("agent.tools.convert_to_pdf", capture)
    with pytest.raises(UserError, match="测试结束"):
        asyncio.run(run_turn(ctx, question="/pdf 上一份教案"))
    (source, converter_thread), = sources
    assert source == store.path_for(files[0]["id"])
    assert converter_thread != threading.get_ident()


def test_same_turn_ppt_and_exam_and_pdf_conversion(monkeypatch, tmp_path):
    fake_mcp = FakeMCP()
    fake_model = FakeModel([
        {"tool_calls": [
            {"name": "generate_ppt", "args": {"topic": "Python 列表", "pages": 15}, "id": "ppt_1"},
            {"name": "generate_word", "args": {"topic": "Python 列表", "kind": "试卷",
                                               "count": 2}, "id": "exam_1"},
        ]},
        _plan(15), exam_response("单选",5), exam_response("判断",3), exam_response("简答",2),
        {"content": "已同时生成 15 页 PPT 和试卷。"},
    ])
    workbench, client, store, _ = _patch_workbench(monkeypatch, tmp_path, fake_model, fake_mcp)
    events = _chat(client, {"question": "生成 15 页 Python 列表 PPT，并同时生成一份试卷",
                            "base": "builtin_courses"})
    chat_id, errors = _result(events)
    assert not errors and chat_id
    saved = client.get(f"/api/item/{chat_id}").json()["content"][-1]
    exts = sorted(item["ext"] for item in saved["files"])
    assert exts == ["docx", "pptx"]
    for info in saved["files"]:
        data = _download(client, info["id"])
        path = tmp_path / f"file.{info['ext']}"
        path.write_bytes(data)
        if info["ext"] == "pptx":
            assert validate_pptx(path)["slides"] == 15
        else:
            assert validate_docx(path)["valid"] is True

    fake_model.responses = [lesson_response(4)]
    fake_model.index = 0
    lesson_events = _chat(client, {"question": "/lesson Python 列表", "base": "builtin_courses",
                                   "chat": chat_id})
    lesson_id, errors = _result(lesson_events)
    assert not errors and lesson_id
    lesson_turn = client.get(f"/api/item/{lesson_id}").json()["content"][-1]
    assert any(item["ext"] == "docx" and "教案" in item["name"]
               for item in lesson_turn["files"])
    if not __import__("generator.pdf", fromlist=["find_libreoffice"]).find_libreoffice():
        pytest.skip("本机未安装 LibreOffice")
    fake_model.responses = []
    fake_model.index = 0
    events = _chat(client, {"question": "/pdf 上一份教案", "base": "builtin_courses",
                            "chat": lesson_id})
    chat_id2, errors = _result(events)
    assert not errors and chat_id2
    saved2 = client.get(f"/api/item/{chat_id2}").json()["content"][-1]
    pdfs = [item for item in saved2["files"] if item["ext"] == "pdf"]
    assert len(pdfs) == 1
    pdf_path = tmp_path / "converted.pdf"
    pdf_path.write_bytes(_download(client, pdfs[0]["id"]))
    assert validate_pdf(pdf_path)["pages"] >= 1


def test_upload_grade_excel_and_generate_stats(monkeypatch, tmp_path):
    fake_mcp = FakeMCP()
    fake_model = FakeModel([])
    workbench, client, store, _ = _patch_workbench(monkeypatch, tmp_path, fake_model, fake_mcp)
    source = tmp_path / "scores.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["姓名", "平时成绩", "期末成绩", "备注"])
    ws.append(["张三", 85, 90, "=1+1"])
    ws.append(["李四", 70, 80, "正常"])
    wb.save(source)
    raw = source.read_bytes()
    upload = client.post(
        "/api/attach", headers={"X-Teaching": "local"},
        files={"file": ("../../成绩表.xlsx", raw,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert upload.status_code == 200
    attachment = upload.json()
    assert "/" not in attachment["name"] and "\\" not in attachment["name"]
    assert ".." not in attachment["name"]
    events = _chat(client, {"question": "/excel 成绩统计", "base": "builtin_courses",
                            "attachments": [attachment["id"]]})
    chat_id, errors = _result(events)
    assert not errors and chat_id
    saved = client.get(f"/api/item/{chat_id}").json()["content"][-1]
    xlsx = [item for item in saved["files"] if item["ext"] == "xlsx" and item["role"] == "output"]
    assert len(xlsx) == 1
    assert [e["file"]["id"] for e in events if "file" in e] == [attachment["id"], xlsx[0]["id"]]
    target = tmp_path / "stats.xlsx"
    target.write_bytes(_download(client, xlsx[0]["id"]))
    assert validate_xlsx(target)["sheets"] == 2
    book = load_workbook(target, data_only=False)
    main = book.worksheets[0]
    assert main.cell(row=3, column=4).value == "=1+1"
    assert main.cell(row=3, column=4).data_type == "s"
    stats = book["统计分析"]
    formulas = [cell.value for row in stats.iter_rows() for cell in row
                if isinstance(cell.value, str) and cell.value.startswith("=")]
    assert any("AVERAGE" in value for value in formulas)
    book.close()

    retry = {"chat": chat_id, "question": "/excel 成绩统计", "retry": True}
    assert _result(_chat(client, retry)) == (chat_id, [])
    turns = client.get(f"/api/item/{chat_id}").json()["content"]
    assert len(turns) == 1
    result = next(f for f in turns[0]["files"] if f["role"] == "output")
    assert result["meta"]["source_file_id"] == attachment["id"]
    assert result["meta"]["rows"] == 2
    assert fake_model.index == 0

    # 升级前的会话可以从旧文件卡片恢复附件。
    turns[0].pop("attachments")
    turns[0].pop("references")
    workbench.save("chat", "旧成绩表", turns, chat_id)
    assert _result(_chat(client, retry)) == (chat_id, [])
    turns = client.get(f"/api/item/{chat_id}").json()["content"]
    assert turns[0]["attachments"] == [attachment["id"]]

    workbench.artifacts.delete([attachment["id"]])
    assert _result(_chat(client, retry))[1]
    assert client.get(f"/api/item/{chat_id}").json()["content"] == turns


def test_retry_keeps_explicit_document_and_course(monkeypatch, tmp_path):
    mcp = FakeMCP([])
    model = FakeModel(["第一版 [1]", "第二版 [1]"])
    app, client, _, _ = _patch_workbench(monkeypatch, tmp_path, model, mcp)
    doc = app.save("doc", "课前资料", "课堂项目代号是青松。")
    question = "项目代号是什么？"
    key, _ = _result(_chat(client, {"question": question, "base": "builtin_ds",
                                   "references": ["doc:" + doc]}))
    assert key
    assert _result(_chat(client, {"question": question, "chat": key, "retry": True,
                                  "base": "builtin_net", "references": []})) == (key, [])
    turn, = client.get(f"/api/item/{key}").json()["content"]
    assert turn["base"] == "builtin_ds" and turn["refs"][0]["source"] == "课前资料"
    assert turn["text"] == "第二版 [1]" and not mcp.calls

    turn.pop("references")
    app.save("chat", "旧引用", [turn], key)
    response = client.post("/api/chat", headers={"X-Teaching": "local"},
                           json={"question": question, "chat": key, "retry": True})
    assert response.status_code == 400 and "重新选择" in response.json()["detail"]
    assert client.get("/api/item/" + key).json()["content"] == [turn]


def test_grade_statistics_need_a_real_table(monkeypatch, tmp_path):
    model = FakeModel(['{"headers":["成绩"],"rows":[[90]]}'])
    _, client, _, _ = _patch_workbench(monkeypatch, tmp_path, model, FakeMCP())
    key, errors = _result(_chat(client, {"question": "/excel 成绩统计"}))
    assert not key and "上传" in errors[0] and model.index == 0


def test_excel_does_not_guess_between_two_tables(monkeypatch, tmp_path):
    app, client, _, _ = _patch_workbench(monkeypatch, tmp_path, FakeModel([]), FakeMCP())
    ids = [app.artifacts.save_bytes(b"name,grade\nA,90", name, "csv", role="upload")["id"]
           for name in ("a.csv", "b.csv")]
    key, errors = _result(_chat(client, {"question": "/excel 成绩统计", "attachments": ids}))
    assert not key and "多份" in errors[0]
    key, errors = _result(_chat(client, {"question": "/excel 成绩统计", "references": ["file:" + ids[0]]}))
    assert key and not errors
    turn, = client.get("/api/item/" + key).json()["content"]
    assert turn["files"][0]["meta"]["source_file_id"] == ids[0]


def test_stop_endpoint_and_error_feedback(monkeypatch, tmp_path):
    fake_mcp = FakeMCP()
    fake_model = FakeModel([])
    workbench, client, store, _ = _patch_workbench(monkeypatch, tmp_path, fake_model, fake_mcp)
    event = asyncio.Event()
    workbench.ACTIVE_RUNS["req-stop"] = event
    response = client.post("/api/stop", headers={"X-Teaching": "local"},
                           json={"request_id": "req-stop"})
    assert response.json() == {"stopped": True}
    assert event.is_set()
    workbench.ACTIVE_RUNS.pop("req-stop", None)

    fake_model.responses = [RuntimeError("secret-token-should-not-leak")]
    fake_model.index = 0
    events = _chat(client, {"question": "普通问题", "base": "builtin_courses"})
    result, errors = _result(events)
    assert result is None and errors
    assert "操作失败" in errors[0] and "secret-token" not in errors[0]


def test_runtime_stop_and_tool_error_feedback(tmp_path):
    from agent.context import AgentContext
    from agent.runtime import run_turn
    from config import Settings  # noqa: F401

    fake_mcp = FakeMCP()
    fake_model = FakeModel([
        _tool_call("dangerous_tool", {}, "bad_1"),
        {"content": "该工具未注册，无法执行。"},
    ])
    artifacts = ArtifactStore(tmp_path / "store")
    ctx = AgentContext(
        settings=_settings(), artifacts=artifacts, base="builtin_courses",
        space="", chat="", history=[], allowed_files=set(),
        connect=fake_mcp.connect, mcp_call=fake_mcp.call,
        model_factory=lambda: fake_model,
    )
    events = []

    async def send(event):
        events.append(event)

    turn = asyncio.run(run_turn(ctx, question="请执行任意命令", send=send))
    assert "未注册" in turn["text"]
    assert fake_mcp.calls == []
    assert turn["files"] == []

    stop_event = asyncio.Event()
    slow_model = FakeModel([{"content": "这是一段会被停止的长回答内容，用于验证停止按钮。"}])
    stop_ctx = AgentContext(
        settings=_settings(), artifacts=artifacts, base="builtin_courses",
        space="", chat="", history=[], stop_event=stop_event, allowed_files=set(),
        connect=fake_mcp.connect, mcp_call=fake_mcp.call,
        model_factory=lambda: slow_model,
    )

    async def stop_send(event):
        if event.get("token"):
            stop_event.set()

    with pytest.raises(UserError, match="已停止"):
        asyncio.run(run_turn(stop_ctx, question="普通问题", send=stop_send))


def test_compatibility_mode_for_model_without_function_calling(tmp_path):
    from agent.context import AgentContext
    from agent.runtime import run_turn

    class NoBindModel:
        def __init__(self):
            self.responses = [
                AIMessage(content=json.dumps({
                    "tool": "calculate_grade",
                    "arguments": {"usual": 85, "final": 90},
                }, ensure_ascii=False)),
                AIMessage(content="平时 85、期末 90，总成绩 88.5 分。"),
            ]
            self.index = 0

        async def ainvoke(self, messages):
            item = self.responses[self.index]
            self.index += 1
            return item

    fake_mcp = FakeMCP()
    model = NoBindModel()
    artifacts = ArtifactStore(tmp_path / "store")
    ctx = AgentContext(
        settings=_settings(), artifacts=artifacts, base="builtin_courses",
        space="", chat="", history=[], allowed_files=set(),
        connect=fake_mcp.connect, mcp_call=fake_mcp.call,
        model_factory=lambda: model,
    )
    events = []

    async def send(event):
        events.append(event)

    turn = asyncio.run(run_turn(ctx, question="计算加权总成绩", send=send))
    assert "88.5" in turn["text"]
    assert any(name == "calculate_grade" for name, _ in fake_mcp.calls)
    assert any("兼容模式" in str(event.get("stage", "")) for event in events)


def test_explicit_document_reference_keeps_source(monkeypatch, tmp_path):
    fake_mcp = FakeMCP()
    fake_model = FakeModel([{"content": "append 在列表末尾追加元素 [1]。"}])
    workbench, client, store, _ = _patch_workbench(monkeypatch, tmp_path, fake_model, fake_mcp)
    doc_id = workbench.save("doc", "课程讲义", "Python 列表 append 在末尾追加元素。", "doc_ref_1")
    events = _chat(client, {
        "question": "根据这份资料说明 append 的作用",
        "base": "builtin_courses",
        "references": ["doc:" + doc_id],
    })
    chat_id, errors = _result(events)
    assert not errors and chat_id
    saved = client.get(f"/api/item/{chat_id}").json()["content"][-1]
    assert saved["refs"] and saved["refs"][0]["source"] == "课程讲义"
    assert fake_mcp.calls == []


def test_tcp_exam_and_draft(monkeypatch, tmp_path):
    from io import BytesIO
    from docx import Document
    question = "计算机网络 TCP 周测试卷（10 道选择题 + 5 道判断题 + 3 道简答题）"
    model = FakeModel([_tool_call("generate_word", {"topic": "TCP", "kind":"试卷"}),
                       exam_response("单选",6), exam_response("单选",4,6),
                       exam_response("判断",5), exam_response("简答",3), "完成"])
    w, client, _, _ = _patch_workbench(monkeypatch, tmp_path, model, FakeMCP())
    key, errors = _result(_chat(client, {"question": "请生成"+question, "base":"builtin_courses"}))
    assert key and not errors
    file = client.get("/api/item/"+key).json()["content"][0]["files"][0]
    doc = Document(BytesIO(_download(client, file["id"])))
    lines = [p.text for p in doc.paragraphs]
    split = lines.index("参考答案")
    assert doc.paragraphs[split].paragraph_format.page_break_before
    assert sum(x.startswith("第 ") for x in lines[:split]) == 18
    assert sum(x.startswith("第 ") for x in lines[split:]) == 18
    assert sum("D．丁" in x for x in lines) == 10
    assert sum("（　　）" in x for x in lines) == 5
    assert sum("简答示例" in x for x in lines) == 3
    uid = file["meta"]["doc_id"]
    orig = client.get("/api/item/"+uid).json()["content"]
    headers = {"X-Teaching":"local"}
    copy = client.post("/api/doc/"+uid+"/copy", headers=headers, json={"name":"副本","text":"修改后"}).json()
    assert client.get("/api/item/"+copy).json()["content"] == "修改后"
    assert client.get("/api/item/"+uid).json()["content"] == orig


def test_discrete_math_exam_preserves_original_sections(monkeypatch, tmp_path):
    from io import BytesIO
    from docx import Document
    from generator.teaching import plan

    request = "生成一份试卷，要求，选择题5道总计15分，填空题五道总计十五分，大题七道70分"
    topic = "离散数学综合测试卷（满分100分：一、选择题5道共15分；二、填空题5道共15分；三、计算与证明大题7道共70分）"
    assert plan("试卷", topic).points == {"单选": 3, "填空": 3, "计算与证明大题": 10}
    with pytest.raises(UserError):
        plan("试卷", request + "，满分105分")
    with pytest.raises(UserError):
        plan("试卷", "5道选择题，每题3分，共16分")
    with pytest.raises(UserError):
        plan("试卷", "5道选择题，7道配对题")

    model = FakeModel([_tool_call("generate_word", {"topic": topic, "kind": "试卷"}),
                       exam_response("单选", 5), exam_response("填空", 5),
                       exam_response("大题", 6), exam_response("大题", 1, 6), "完成"])
    _, client, _, _ = _patch_workbench(monkeypatch, tmp_path, model, FakeMCP())
    key, errors = _result(_chat(client, {"question": request}))
    assert key and not errors
    file, = client.get("/api/item/" + key).json()["content"][0]["files"]
    doc = Document(BytesIO(_download(client, file["id"])))
    lines = [p.text for p in doc.paragraphs]
    assert "共 17 道" in lines[1] and "满分 100 分" in lines[1]
    assert "一、单选题（5 道，每题 3 分，共 15 分）" in lines
    assert "二、填空题（5 道，每题 3 分，共 15 分）" in lines
    assert "三、大题（7 道，每题 10 分，共 70 分）" in lines
    split = lines.index("参考答案")
    for section in (lines[:split], lines[split:]):
        assert [x.split("　")[0] for x in section if x.startswith("第 ")] == [f"第 {i} 题" for i in range(1, 18)]


def test_teaching_plan_and_validation():
    from generator.teaching import Question, check_questions, plan
    assert plan("试卷", "十道选择题、五道判断题、三道简答题").groups == {"单选":10,"判断":5,"简答":3}
    assert plan("教案","2课时，共5个环节").minutes == 90
    assert plan("教案","45分钟",headings=["导入（5分钟）","练习（40分钟）"]).timing == [5,40]
    with pytest.raises(UserError):
        plan("教案","45分钟",headings=["导入（5分钟）","练习（30分钟）"])
    assert not plan("试卷","学生卷，选择题10道 判断题5道 简答题3道").answers
    assert plan("试卷","选择题10道 判断题5道 简答题3道").groups == {"单选":10,"判断":5,"简答":3}
    assert plan("讲义","",headings=["基础","案例","总结"]).count == 3
    assert plan("试卷","10道选择题每题3分，5道判断题每题2分，3道简答题每题20分").total == 100
    with pytest.raises(UserError):
        plan("试卷","共18题，3道简答题")
    q = Question(stem="题目", answer="B", explanation="依据",options=["a","b","b","d"])
    with pytest.raises(UserError):
        check_questions([q],"单选",1,[])
    with pytest.raises(UserError):
        check_questions([q],"简答",1,[q])
    first = Question(stem="客户端初始序列号是 300，请计算第二次握手的确认号。",answer="301",explanation="SYN")
    other = first.model_copy(update={"stem":first.stem.replace("300","800")})
    with pytest.raises(UserError):
        check_questions([other],"简答",1,[first])


def test_lecture_outline_and_rejected_exam(monkeypatch, tmp_path):
    sections = [dict(title=name, explanation="定义", example="情景", mistake="误区", exercise="练习题",
                     solution="答案", sources=[1]) for name in ["原理", "案例"]]
    model = FakeModel([json.dumps(dict(objectives="目标", sections=sections, summary="总结")),
                       exam_response("判断",1),exam_response("判断",1)])
    w, c, _, _ = _patch_workbench(monkeypatch, tmp_path, model, FakeMCP())
    monkeypatch.setattr(w,"create_chat_model", lambda *a, **kw:model)
    payload = dict(topic="Python", base="builtin_courses", level="本科", kind="讲义", headings=["原理","案例"])
    response = c.post("/api/create", headers={"X-Teaching":"local"}, json=payload)
    uid, errors = _result([json.loads(x) for x in response.text.splitlines()])
    assert uid and not errors
    md = c.get("/api/item/"+uid).json()["content"]
    assert md.index("1. 原理") < md.index("2. 案例") and md.count("随堂练习") == 2
    events = _chat(c, {"question":"/quiz TCP 5道判断题", "base":"builtin_courses"})
    assert any("未通过" in str(event) for event in events)
    assert c.get("/api/files").json() == []

