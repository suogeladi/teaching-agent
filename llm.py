"""LangChain 模型初始化与调用辅助函数。"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

import httpx
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import Runnable
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from config import Settings
from prompts import build_chat_prompt

MINIMAL_SYSTEM_MESSAGE = "你是一名耐心、严谨的 AI 教学助手，请使用清晰的中文回答。"


def create_chat_model(settings: Settings, *, follow_redirects: bool = True) -> ChatOpenAI:
    """根据环境变量配置创建 ChatOpenAI；缺少 API Key 时立即给出中文提示。"""
    api_key = settings.require_openai_api_key()
    kwargs: dict[str, Any] = {
        "model": settings.openai_model,
        "temperature": settings.llm_temperature,
        "timeout": settings.llm_timeout,
        "api_key": api_key,
        "max_retries": 1,
    }
    if settings.openai_base_url:
        kwargs["base_url"] = settings.openai_base_url
    if not follow_redirects:
        # 避免把已绑定的密钥随 3xx 重定向带到另一个地址。
        try:
            host = (urlsplit(settings.openai_base_url or "").hostname or "").lower()
        except ValueError:
            host = ""
        trust_env = host not in ("127.0.0.1", "localhost", "::1")
        kwargs["http_client"] = httpx.Client(
            follow_redirects=False, timeout=settings.llm_timeout, trust_env=trust_env
        )
        kwargs["http_async_client"] = httpx.AsyncClient(
            follow_redirects=False, timeout=settings.llm_timeout, trust_env=trust_env
        )
    return ChatOpenAI(**kwargs)


def create_openai_embeddings(settings: Settings) -> OpenAIEmbeddings:
    """创建真实 Embedding 模型，仅在用户显式要求真实向量验证时使用。"""
    kwargs: dict[str, Any] = {
        "model": settings.require_embedding_model(),
        # OpenAI 兼容服务接收原文，避免发送 OpenAI 专用的 token 编号。
        "check_embedding_ctx_length": False,
        "model_kwargs": {"encoding_format": "float"},
        "api_key": settings.require_openai_api_key(),
        "timeout": settings.llm_timeout,
        "max_retries": 1,
    }
    if settings.openai_base_url:
        kwargs["base_url"] = settings.openai_base_url
    return OpenAIEmbeddings(**kwargs)


def extract_response_text(message: AIMessage | BaseMessage) -> str:
    """兼容字符串和内容块列表两种 AIMessage.content 形式。"""
    content = message.content
    if isinstance(content, str):
        return content.strip()

    parts: list[str] = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and isinstance(block.get("text"), str):
            parts.append(block["text"])
    return "\n".join(parts).strip()


def ask_question(question: str, settings: Settings) -> str:
    """通过 ChatOpenAI.invoke() 发起一次最小中文教学问答。"""
    question = question.strip()
    if not question:
        raise ValueError("问题不能为空。")

    model = create_chat_model(settings)
    messages = [
        SystemMessage(content=MINIMAL_SYSTEM_MESSAGE),
        HumanMessage(content=question),
    ]
    response = model.invoke(messages)
    answer = extract_response_text(response)
    if not answer:
        raise RuntimeError("模型返回了空内容，请稍后重试。")
    return answer


def build_teaching_chain(
    settings: Settings,
    model: Runnable | None = None,
) -> Runnable:
    """构建 ChatPromptTemplate | ChatOpenAI | StrOutputParser 的 LCEL 管道。

    model 参数用于离线测试时注入假模型；正常调用时由 settings 创建 ChatOpenAI。
    """
    chat_model = model if model is not None else create_chat_model(settings)
    return build_chat_prompt() | chat_model | StrOutputParser()


def ask_with_teaching_prompt(
    settings: Settings,
    prompt_inputs: dict[str, str],
) -> str:
    """运行教学助手 LCEL 管道并返回解析后的纯文本。"""
    chain = build_teaching_chain(settings)
    answer = chain.invoke(prompt_inputs)
    if not isinstance(answer, str) or not answer.strip():
        raise RuntimeError("模型返回了空内容，请稍后重试。")
    return answer.strip()
