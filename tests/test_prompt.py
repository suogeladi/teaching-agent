"""Prompt Template 与 LCEL 的离线测试，不需要 API Key。"""

from __future__ import annotations

from langchain_core.language_models.fake_chat_models import FakeListChatModel

from config import Settings
from examples.prompt_demo import main as prompt_demo_main
from llm import build_teaching_chain
from prompts import (
    DEFAULT_PROMPT_INPUTS,
    OUTPUT_SECTIONS,
    build_chat_prompt,
    build_prompt_template,
)

PLACEHOLDER_SETTINGS = Settings(
    openai_api_key=None,
    openai_base_url=None,
    openai_model="test-model",
    openai_embedding_model=None,
    llm_temperature=0.0,
    llm_timeout=5.0,
    milvus_uri="http://localhost:19530",
    milvus_token=None,
)


def _assert_five_sections(text: str) -> None:
    for index, section in enumerate(OUTPUT_SECTIONS, start=1):
        assert f"{index}. {section}" in text


def test_prompt_template_formats_without_api_key() -> None:
    text = build_prompt_template().format(**DEFAULT_PROMPT_INPUTS)
    assert isinstance(text, str)
    for value in DEFAULT_PROMPT_INPUTS.values():
        assert value in text
    _assert_five_sections(text)


def test_chat_prompt_formats_system_and_human_messages() -> None:
    messages = build_chat_prompt().format_messages(**DEFAULT_PROMPT_INPUTS)
    assert [message.type for message in messages] == ["system", "human"]
    assert DEFAULT_PROMPT_INPUTS["question"] in messages[1].content
    assert DEFAULT_PROMPT_INPUTS["subject"] in messages[1].content
    _assert_five_sections(messages[0].content)


def test_templates_declare_all_expected_variables() -> None:
    expected = set(DEFAULT_PROMPT_INPUTS)
    assert set(build_prompt_template().input_variables) == expected
    assert set(build_chat_prompt().input_variables) == expected


def test_lcel_pipeline_with_fake_model_does_not_need_api_key() -> None:
    expected = "1. 知识点解释\n这是离线假模型返回的固定文本。"
    fake_model = FakeListChatModel(responses=[expected])

    chain = build_teaching_chain(PLACEHOLDER_SETTINGS, model=fake_model)
    result = chain.invoke(DEFAULT_PROMPT_INPUTS)

    assert isinstance(result, str)
    assert result == expected


def test_prompt_demo_runs_offline(monkeypatch, capsys) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert prompt_demo_main([]) == 0
    output = capsys.readouterr().out
    assert "ChatPromptTemplate 格式化后的消息" in output
    assert "PromptTemplate 格式化后的完整提示词" in output
    assert DEFAULT_PROMPT_INPUTS["question"] in output
    _assert_five_sections(output)
