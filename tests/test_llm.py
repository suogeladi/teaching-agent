"""配置读取与 LLM 调用测试；真实调用仅在存在 API Key 时执行。"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

import main as main_module
from config import ConfigurationError, Settings, load_settings
from llm import (
    ask_question,
    create_chat_model,
    create_openai_embeddings,
)


def _settings_without_key() -> Settings:
    return replace(load_settings(), openai_api_key=None, openai_base_url=None)


def test_env_example_contains_required_keys() -> None:
    env_example = Path(__file__).resolve().parents[1] / ".env.example"
    lines = env_example.read_text(encoding="utf-8").splitlines()
    keys = {
        line.split("=", 1)[0]
        for line in lines
        if "=" in line and not line.startswith("#")
    }
    assert {"OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "MILVUS_URI"} <= keys
    assert "OPENAI_API_KEY=" in lines


def test_load_settings_reads_environment(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-real")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.setenv("OPENAI_EMBEDDING_MODEL", "test-embedding-model")
    monkeypatch.setenv("LLM_TEMPERATURE", "0.7")
    monkeypatch.setenv("LLM_TIMEOUT", "12.5")
    monkeypatch.setenv("MILVUS_URI", "http://127.0.0.1:19530")
    monkeypatch.setenv("MILVUS_TOKEN", "test-token-not-real")

    settings = load_settings(env_file=None)

    assert settings.openai_api_key == "test-key-not-real"
    assert settings.openai_base_url == "https://example.invalid/v1"
    assert settings.openai_model == "test-model"
    assert settings.openai_embedding_model == "test-embedding-model"
    assert settings.llm_temperature == 0.7
    assert settings.llm_timeout == 12.5
    assert settings.milvus_uri == "http://127.0.0.1:19530"
    assert settings.milvus_token == "test-token-not-real"


def test_invalid_temperature_has_chinese_error(monkeypatch) -> None:
    monkeypatch.delenv("LLM_TEMPERATURE", raising=False)
    monkeypatch.setenv("LLM_TEMPERATURE", "not-a-number")
    with pytest.raises(ConfigurationError, match="LLM_TEMPERATURE"):
        load_settings(env_file=None)


def test_missing_key_gives_chinese_hint_before_any_call() -> None:
    settings = _settings_without_key()
    with pytest.raises(ConfigurationError) as exc_info:
        create_chat_model(settings)
    assert "未检测到 OPENAI_API_KEY" in str(exc_info.value)
    assert "填写有效的 API Key" in str(exc_info.value)


def test_main_without_key_exits_cleanly(monkeypatch, capsys) -> None:
    settings = _settings_without_key()
    monkeypatch.setattr(main_module, "load_settings", lambda: settings)

    exit_code = main_module.main()

    output = capsys.readouterr().out
    assert exit_code == 2
    assert "[配置提示]" in output
    assert "OPENAI_API_KEY" in output


def test_chat_model_accepts_configured_parameters_without_network() -> None:
    settings = replace(
        _settings_without_key(),
        openai_api_key="test-key-not-real",
        openai_base_url="https://example.invalid/v1",
        openai_model="test-model",
        llm_temperature=0.15,
        llm_timeout=11.0,
    )
    model = create_chat_model(settings)
    assert model.model_name == "test-model"
    assert model.temperature == 0.15
    assert model.request_timeout == 11.0
    assert model.openai_api_base == "https://example.invalid/v1"


def test_embedding_factory_accepts_config_without_network() -> None:
    settings = replace(
        _settings_without_key(),
        openai_api_key="test-key-not-real",
        openai_base_url="https://example.invalid/v1",
        openai_embedding_model="test-embedding-model",
        llm_timeout=11.0,
    )
    embeddings = create_openai_embeddings(settings)
    assert embeddings.model == "test-embedding-model"
    assert embeddings.openai_api_base == "https://example.invalid/v1"
    assert embeddings.request_timeout == 11.0


def test_missing_embedding_model_has_chinese_hint() -> None:
    settings = replace(
        _settings_without_key(),
        openai_api_key="test-key-not-real",
        openai_embedding_model=None,
    )
    with pytest.raises(ConfigurationError) as exc_info:
        create_openai_embeddings(settings)
    assert "OPENAI_EMBEDDING_MODEL" in str(exc_info.value)
    assert "离线模拟向量" in str(exc_info.value)


@pytest.mark.skipif(
    not load_settings().openai_api_key,
    reason="未配置 OPENAI_API_KEY，跳过真实 LLM 调用",
)
def test_real_llm_call() -> None:
    settings = load_settings()
    answer = ask_question("请只回复四个字：测试通过", settings)
    assert answer.strip()
