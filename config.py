"""项目配置：统一从环境变量和项目根目录的 .env 文件读取。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_MILVUS_URI = "http://localhost:19530"
DEFAULT_TEMPERATURE = 0.2
DEFAULT_TIMEOUT = 30.0


class ConfigurationError(ValueError):
    """配置缺失或格式错误时抛出的异常，消息可直接展示给使用者。"""


@dataclass(frozen=True, slots=True)
class Settings:
    """一次加载得到的不可变配置对象。"""

    openai_api_key: str | None
    openai_base_url: str | None
    openai_model: str
    openai_embedding_model: str | None
    llm_temperature: float
    llm_timeout: float
    milvus_uri: str
    milvus_token: str | None

    def require_openai_api_key(self) -> str:
        """返回 API Key；缺失时给出中文提示，不发起任何网络请求。"""
        if not self.openai_api_key:
            raise ConfigurationError(
                "未检测到 OPENAI_API_KEY。请复制 .env.example 为 .env，"
                "填写有效的 API Key 后重试。"
            )
        return self.openai_api_key

    def require_embedding_model(self) -> str:
        """返回真实 Embedding 模型名；仅在显式启用真实向量测试时调用。"""
        if not self.openai_embedding_model:
            raise ConfigurationError(
                "未配置 OPENAI_EMBEDDING_MODEL。离线模拟向量无需该配置；"
                "如需真实验证，请在 .env 中填写可用的 Embedding 模型。"
            )
        return self.openai_embedding_model


def _optional(name: str) -> str | None:
    """读取可选字符串：空串和纯空白都视为未设置。"""
    value = os.getenv(name, "").strip()
    return value or None


def _read_temperature() -> float:
    raw = os.getenv("LLM_TEMPERATURE", "").strip()
    if not raw:
        return DEFAULT_TEMPERATURE
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigurationError(
            f"环境变量 LLM_TEMPERATURE 应为数字，当前值为 {raw!r}。"
        ) from exc
    if not 0.0 <= value <= 2.0:
        raise ConfigurationError("环境变量 LLM_TEMPERATURE 应在 0 到 2 之间。")
    return value


def _read_timeout() -> float:
    raw = os.getenv("LLM_TIMEOUT", "").strip()
    if not raw:
        return DEFAULT_TIMEOUT
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigurationError(
            f"环境变量 LLM_TIMEOUT 应为数字（秒），当前值为 {raw!r}。"
        ) from exc
    if value <= 0:
        raise ConfigurationError("环境变量 LLM_TIMEOUT 应大于 0 秒。")
    return value


def load_settings(env_file: str | Path | None = DEFAULT_ENV_FILE) -> Settings:
    """加载 .env 并构造配置。

    python-dotenv 使用 override=False，因此操作系统或终端中已存在的环境变量
    优先于 .env，便于在不同终端临时切换模型或服务地址。
    """
    if env_file is not None:
        path = Path(env_file)
        if path.is_file():
            load_dotenv(dotenv_path=path, override=False, encoding="utf-8")

    return Settings(
        openai_api_key=_optional("OPENAI_API_KEY"),
        openai_base_url=_optional("OPENAI_BASE_URL"),
        openai_model=_optional("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL,
        openai_embedding_model=_optional("OPENAI_EMBEDDING_MODEL"),
        llm_temperature=_read_temperature(),
        llm_timeout=_read_timeout(),
        milvus_uri=_optional("MILVUS_URI") or DEFAULT_MILVUS_URI,
        milvus_token=_optional("MILVUS_TOKEN"),
    )
