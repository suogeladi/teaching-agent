"""v0.3.0 设置隔离、地址绑定、导出白名单与模拟服务验证。"""
from __future__ import annotations

import json
import os
import threading
from contextlib import contextmanager
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import web_settings
from config import Settings, load_settings
from llm import create_chat_model, create_openai_embeddings
from runtime_errors import UserError


def baseline(base_url: str, key: str | None = "env-key") -> Settings:
    return replace(
        load_settings(env_file=None),
        openai_api_key=key,
        openai_base_url=base_url,
        openai_model="env-model",
        openai_embedding_model="embed-model",
        llm_timeout=5.0,
    )


def preferences() -> dict:
    return {
        "language": "zh-CN",
        "theme": "light",
        "accent": "violet",
        "fontSize": 14,
        "toggles": {
            "expandSidebar": True,
            "recentChats": True,
            "recentDocs": True,
            "quickTools": True,
            "animations": True,
        },
    }


@contextmanager
def mock_service(redirect: str | None = None):
    requests: list[dict] = []
    proxy_keys = (
        "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
        "http_proxy", "https_proxy", "all_proxy", "no_proxy",
    )
    saved_proxy = {key: os.environ.get(key) for key in proxy_keys}
    for key in proxy_keys:
        os.environ.pop(key, None)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _record(self, body: bytes = b""):
            requests.append({
                "method": self.command,
                "path": self.path,
                "auth": self.headers.get("Authorization"),
                "body": body.decode("utf-8") if body else "",
            })

        def _send(self, status: int, payload: dict | None = None, headers: dict | None = None):
            body = json.dumps(payload or {}).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._record()
            if redirect:
                self._send(302, headers={"Location": redirect})
            elif self.path.endswith("/models"):
                self._send(200, {"data": [{"id": "m-a"}, {"id": "m-b"}]})
            else:
                self._send(404, {})

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length)
            self._record(raw_body)
            if redirect:
                self._send(302, headers={"Location": redirect})
            elif self.path.endswith("/chat/completions"):
                try:
                    model = json.loads(raw_body.decode("utf-8")).get("model", "m-a")
                except ValueError:
                    model = "m-a"
                self._send(200, {
                    "id": "chatcmpl-test",
                    "object": "chat.completion",
                    "created": 1,
                    "model": model,
                    "choices": [{
                        "index": 0,
                        "message": {"role": "assistant", "content": "ok"},
                        "finish_reason": "stop",
                    }],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                })
            else:
                self._send(404, {})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1", requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        for key, value in saved_proxy.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def test_model_switch_next_effective_settings_and_embedding_baseline(tmp_path):
    path = tmp_path / "web_settings.json"
    base = baseline("https://env.example.invalid/v1")
    before_payload = web_settings.settings_payload(base, path)
    assert before_payload["key_configured"] is True
    assert before_payload["model"] == "env-model"
    assert "env-key" not in json.dumps(before_payload)

    old, _ = web_settings.effective_chat_settings(base, path)
    saved = web_settings.save_chat_config(
        {"provider": "custom", "base_url": old.openai_base_url, "model": "next-model"},
        base,
        path,
    )
    assert saved["model"] == "next-model"
    assert saved["key_configured"] is True
    assert "env-key" not in json.dumps(saved)

    new, _ = web_settings.effective_chat_settings(base, path)
    assert old.openai_model == "env-model"
    assert new.openai_model == "next-model"
    assert new.openai_api_key == "env-key"
    assert new.openai_embedding_model == "embed-model"
    assert base.openai_base_url == "https://env.example.invalid/v1"
    embeddings = create_openai_embeddings(base)
    assert embeddings.model == "embed-model"
    assert embeddings.openai_api_base == "https://env.example.invalid/v1"


def test_cross_address_does_not_reuse_old_key_and_cache_avoids_repeat(tmp_path):
    path = tmp_path / "web_settings.json"
    with mock_service() as (base_a, requests_a), mock_service() as (base_b, requests_b):
        env = baseline(base_a, "env-key-a")
        web_settings.save_chat_config(
            {"provider": "custom", "base_url": base_a, "model": "m-a", "api_key": "secret-a"},
            env, path,
        )
        first = web_settings.fetch_models(
            {"provider": "custom", "base_url": base_a}, env, path, use_cache=True
        )
        second = web_settings.fetch_models(
            {"provider": "custom", "base_url": base_a}, env, path, use_cache=True
        )
        assert first["models"] == ["m-a", "m-b"]
        assert first["cached"] is False and second["cached"] is True
        assert len(requests_a) == 1
        assert requests_a[0]["auth"] == "Bearer secret-a"

        saved = web_settings.save_chat_config(
            {"provider": "custom", "base_url": base_b, "model": "m-b"}, env, path,
        )
        assert saved["key_configured"] is False
        assert web_settings.reveal_api_key(env, path) is None
        effective, _ = web_settings.effective_chat_settings(env, path)
        assert effective.openai_base_url == base_b
        assert effective.openai_api_key is None

        result = web_settings.test_connection(
            {"provider": "custom", "base_url": base_b, "model": "m-b"}, env, path
        )
        assert result["ok"] is True
        assert len(requests_b) == 1
        assert requests_b[0]["auth"] is None
        assert json.loads(requests_b[0]["body"])["model"] == "m-b"


def test_next_chat_request_uses_switched_model_and_old_capture_stays(tmp_path):
    path = tmp_path / "web_settings.json"
    with mock_service() as (base_a, requests):
        env = baseline(base_a, "env-key-a")
        before, _ = web_settings.effective_chat_settings(env, path)
        web_settings.save_chat_config(
            {"provider": "custom", "base_url": base_a, "model": "switched-model",
             "api_key": "secret-a"},
            env, path,
        )
        after, _ = web_settings.effective_chat_settings(env, path)
        assert before.openai_model == "env-model"
        assert after.openai_model == "switched-model"
        response = create_chat_model(after, follow_redirects=False).invoke("ping")
        assert response.content == "ok"
        assert len(requests) == 1
        assert json.loads(requests[0]["body"])["model"] == "switched-model"
        assert requests[0]["auth"] == "Bearer secret-a"
        old_response = create_chat_model(before, follow_redirects=False).invoke("ping")
        assert old_response.content == "ok"
        assert json.loads(requests[1]["body"])["model"] == "env-model"


def test_redirect_is_rejected_without_contacting_target(tmp_path):
    path = tmp_path / "web_settings.json"
    with mock_service() as (base_b, requests_b):
        with mock_service(redirect=base_b + "/chat/completions") as (base_a, requests_a):
            env = baseline(base_a, "env-key-a")
            web_settings.save_chat_config(
                {"provider": "custom", "base_url": base_a, "model": "m-a", "api_key": "secret-a"},
                env, path,
            )
            with pytest.raises(UserError, match="重定向"):
                web_settings.test_connection(
                    {"provider": "custom", "base_url": base_a, "model": "m-a"}, env, path
                )
            assert len(requests_a) == 1
            assert requests_b == []


def test_export_whitelist_and_import_validation_key_binding(tmp_path):
    path = tmp_path / "web_settings.json"
    env = baseline("https://env.example.invalid/v1")
    web_settings.save_chat_config(
        {"provider": "custom", "base_url": "https://env.example.invalid/v1",
         "model": "m-1", "api_key": "super-secret"},
        env, path,
    )
    exported = web_settings.build_export_config(preferences(), env, path)
    exported_text = json.dumps(exported, ensure_ascii=False)
    assert exported["version"] == 1
    assert exported["chat"]["model"] == "m-1"
    assert "super-secret" not in exported_text
    assert "apiKey" not in exported_text and "api_key" not in exported_text

    unchanged = web_settings.describe_config_import(exported, env, path)
    assert unchanged["sameEndpoint"] is True
    assert unchanged["keyWillBeCleared"] is False
    kept = web_settings.import_config(exported, env, path)
    assert kept["key_configured"] is True

    changed = json.loads(exported_text)
    changed["chat"] = {
        "provider": "custom",
        "baseUrl": "https://new.example.invalid/v1",
        "model": "m-2",
    }
    info = web_settings.describe_config_import(changed, env, path)
    assert info["keyWillBeCleared"] is True
    cleared = web_settings.import_config(changed, env, path)
    assert cleared["key_configured"] is False
    assert web_settings.reveal_api_key(env, path) is None

    invalid_cases = []
    bad_key = json.loads(exported_text)
    bad_key["chat"]["apiKey"] = "leak"
    invalid_cases.append(bad_key)
    bad_font = json.loads(exported_text)
    bad_font["preferences"]["fontSize"] = 15
    invalid_cases.append(bad_font)
    bad_url = json.loads(exported_text)
    bad_url["chat"]["baseUrl"] = "ftp://example.invalid/v1"
    invalid_cases.append(bad_url)
    before = web_settings.settings_payload(env, path)
    for invalid in invalid_cases:
        with pytest.raises(UserError):
            web_settings.import_config(invalid, env, path)
        assert web_settings.settings_payload(env, path) == before


def test_public_github_url_strips_credentials():
    assert web_settings._public_github_url(
        "https://user:token@github.com/example/course.git"
    ) == "https://github.com/example/course"
    assert web_settings._public_github_url(
        "git@github.com:example/course.git"
    ) == "https://github.com/example/course"
    assert web_settings._public_github_url("https://gitlab.com/example/course") is None
