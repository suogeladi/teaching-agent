"""工作台接口集成：配置脱敏、清空分类隔离与重启后不重复导入样例。"""
from __future__ import annotations

import importlib
import json
import sys
import types
from contextlib import asynccontextmanager
from dataclasses import replace

from fastapi.testclient import TestClient

import config
from config import load_settings


def test_settings_write_only_and_clear_scope(tmp_path, monkeypatch):
    root = tmp_path / "root"
    (root / "web" / "dist").mkdir(parents=True)
    (root / "outputs").mkdir()
    (root / "outputs" / "sample.md").write_text("# sample", encoding="utf-8")
    store = tmp_path / "store"
    monkeypatch.setenv("TEACHING_STORE_DIR", str(store))
    monkeypatch.setattr(config, "PROJECT_ROOT", root)
    baseline = replace(
        load_settings(env_file=None),
        openai_api_key="env-secret-for-test",
        openai_base_url="https://env.example.invalid/v1",
        openai_model="env-model",
        openai_embedding_model="embed-model",
    )
    monkeypatch.setattr(config, "load_settings", lambda *a, **k: baseline)

    sys.modules.pop("workbench", None)
    workbench = importlib.import_module("workbench")
    client = TestClient(workbench.app, base_url="http://127.0.0.1:8000")
    header = {"X-Teaching": "local"}

    state = client.get("/api/state").json()
    assert any(item["kind"] == "base" for item in state["items"])
    assert any(item["kind"] == "doc" for item in state["items"])
    assert "env-secret-for-test" not in json.dumps(state)

    settings_response = client.get("/api/settings")
    settings = settings_response.json()
    assert settings["key_configured"] is True
    assert "env-secret-for-test" not in settings_response.text
    assert settings_response.headers.get("cache-control") == "no-store"
    payload = {"provider": "custom", "base_url": "https://env.example.invalid/v1", "model": "m"}
    saved = client.post("/api/settings/save", headers=header, json={**payload, "api_key": "new-test-secret"})
    for response in (saved, client.get("/api/settings"), client.post("/api/settings/save", headers=header, json=payload)):
        assert response.status_code == 200 and response.json()["key_configured"]
        assert "new-test-secret" not in response.text
        assert "api_key" not in response.json()
    effective, _ = workbench.web_settings.effective_chat_settings(baseline, workbench.settings_file)
    assert effective.openai_api_key == "new-test-secret"
    reveal = client.post("/api/settings/api-key/reveal", headers=header)
    assert reveal.status_code in (404, 405)
    assert "new-test-secret" not in reveal.text
    assert reveal.headers.get("cache-control") == "no-store"

    exported = client.post(
        "/api/settings/export", headers=header,
        json={
            "preferences": {
                "language": "zh-CN", "theme": "light", "accent": "violet", "fontSize": 14,
                "toggles": {
                    "expandSidebar": True, "recentChats": True, "recentDocs": True,
                    "quickTools": True, "animations": True,
                },
            },
        },
    ).json()
    assert "env-secret-for-test" not in json.dumps(exported)
    assert "new-test-secret" not in json.dumps(exported)

    workbench.save("chat", "会话", [], "chat-test")
    workbench.save("doc", "文档", "正文", "doc-test")
    base_ids = {item["id"] for item in client.get("/api/state").json()["items"] if item["kind"] == "base"}

    cleared_chat = client.post("/api/data/clear/chat", headers=header).json()
    assert cleared_chat == {"kind": "chat", "deleted": 1}
    after_chat = client.get("/api/state").json()["items"]
    assert not any(item["kind"] == "chat" for item in after_chat)
    assert any(item["id"] == "doc-test" for item in after_chat)
    assert {item["id"] for item in after_chat if item["kind"] == "base"} == base_ids

    cleared_doc = client.post("/api/data/clear/doc", headers=header).json()
    assert cleared_doc == {"kind": "doc", "deleted": 2}
    after_doc = client.get("/api/state").json()["items"]
    assert not any(item["kind"] == "doc" for item in after_doc)
    assert {item["id"] for item in after_doc if item["kind"] == "base"} == base_ids
    assert (root / "outputs" / "sample.md").exists()

    about = client.get("/api/about").json()
    assert about["name"] == "知课 AI"
    assert about["version"] == "0.4.0"
    assert "repository" in about

    saved = client.post(
        "/api/settings/save", headers=header,
        json={"provider": "openai", "base_url": "https://api.openai.com/v1",
              "model": "override-model"},
    ).json()
    assert saved["model"] == "override-model"
    reset = client.post("/api/settings/reset", headers=header).json()
    assert reset["model"] == "env-model"
    assert reset["key_configured"] is True

    @asynccontextmanager
    async def fake_connect(_base=None):
        class Session:
            async def list_tools(self):
                return types.SimpleNamespace(tools=[object(), object()])
        yield Session()

    def failing_milvus():
        raise RuntimeError("milvus down")

    monkeypatch.setattr(workbench, "milvus", failing_milvus)
    monkeypatch.setattr(workbench, "connect", fake_connect)
    monkeypatch.setattr(workbench.web_settings, "check_api_status", lambda *a, **k: "api ok")
    diagnostics = client.post("/api/diagnostics", headers=header).json()["services"]
    assert diagnostics["api"]["status"] == "ok"
    assert diagnostics["milvus"]["status"] == "error"
    assert diagnostics["mcp"]["status"] == "ok"

    sys.modules.pop("workbench", None)
    workbench = importlib.import_module("workbench")
    restarted = TestClient(workbench.app, base_url="http://127.0.0.1:8000")
    restarted_items = restarted.get("/api/state").json()["items"]
    assert not any(item["kind"] == "doc" for item in restarted_items)
    assert {item["id"] for item in restarted_items if item["kind"] == "base"} == base_ids

    sys.modules.pop("workbench", None)
