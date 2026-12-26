"""网页问答覆盖配置、模型列表与连接测试。

嵌入、教材入库、教学创作、MCP 与 CLI 继续使用 config.load_settings() 的基线配置；
这里只维护网页智能问答的独立覆盖值，密钥仅保存在本机后端文件中。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import threading
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from config import DEFAULT_OPENAI_MODEL, PROJECT_ROOT, Settings
from runtime_errors import UserError

APP_NAME = "知课 AI"
APP_VERSION = "0.4.0"
CONFIG_VERSION = 1
KEY_MASK = "••••••••"
MODEL_CACHE_TTL = 300.0

PROVIDERS: dict[str, dict[str, Any]] = {
    "siliconflow": {
        "base_url": "https://api.siliconflow.cn/v1",
        "requires_key": True,
    },
    "deepseek": {
        "base_url": "https://api.deepseek.com/v1",
        "requires_key": True,
    },
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "requires_key": True,
    },
    "ollama": {
        "base_url": "http://127.0.0.1:11434/v1",
        "requires_key": False,
    },
    "custom": {
        "base_url": "",
        "requires_key": False,
    },
}

LANGUAGES = {"zh-CN", "en"}
THEMES = {"light", "dark", "system"}
ACCENTS = {"violet", "blue", "emerald", "orange", "rose", "slate"}
FONT_SIZES = {10, 11, 12, 14, 16, 18}
TOGGLE_KEYS = {"expandSidebar", "recentChats", "recentDocs", "quickTools", "animations"}

_MODEL_CACHE: dict[tuple[str, str, str], tuple[float, list[str]]] = {}
_MODEL_LOCK = threading.Lock()


def default_store_path() -> Path:
    configured = os.getenv("ZHike_WEB_SETTINGS_FILE", "").strip()
    return Path(configured) if configured else PROJECT_ROOT / ".teaching" / "web_settings.json"


def _providers_payload() -> list[dict[str, Any]]:
    return [
        {
            "id": key,
            "base_url": value["base_url"],
            "requires_key": value["requires_key"],
        }
        for key, value in PROVIDERS.items()
    ]


def _validate_provider(value: Any) -> str:
    if not isinstance(value, str) or value not in PROVIDERS:
        raise UserError("不支持的模型服务商。")
    return value


def _validate_model(value: Any) -> str:
    if not isinstance(value, str):
        raise UserError("模型 ID 必须是字符串。")
    text = value.strip()
    if not text:
        raise UserError("请选择或填写模型 ID。")
    if len(text) > 200 or any(ord(ch) < 32 or ch.isspace() for ch in text):
        raise UserError("模型 ID 格式无效。")
    return text


def normalize_base_url(value: Any, provider: str) -> str:
    """规范化 OpenAI 兼容 Base URL；拒绝凭据、查询参数和非法地址。"""
    provider = _validate_provider(provider)
    if not isinstance(value, str):
        raise UserError("接口地址必须是字符串。")
    text = value.strip()
    if not text:
        text = PROVIDERS[provider]["base_url"]
    if not text:
        raise UserError("请填写 OpenAI 兼容的 Base URL。")
    if len(text) > 500 or any(ord(ch) < 32 or ch.isspace() for ch in text):
        raise UserError("接口地址格式无效。")
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError as exc:
        raise UserError("接口地址格式无效。") from exc
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise UserError("接口地址应为 http:// 或 https:// 开头的有效地址。")
    if parts.username is not None or parts.password is not None:
        raise UserError("接口地址不能包含账号或密码。")
    if parts.query or parts.fragment:
        raise UserError("接口地址不能包含查询参数或片段。")
    host = parts.hostname.lower()
    if ":" in host:
        host = f"[{host}]"
    default_port = (parts.scheme.lower() == "http" and port == 80) or (
        parts.scheme.lower() == "https" and port == 443
    )
    if port is not None and not default_port:
        host += f":{port}"
    path = parts.path.rstrip("/")
    return f"{parts.scheme.lower()}://{host}{path}"


def infer_provider(base_url: str | None) -> str:
    if not base_url:
        return "openai"
    try:
        parts = urlsplit(base_url)
        host = (parts.hostname or "").lower()
        port = parts.port
    except ValueError:
        return "custom"
    if "siliconflow" in host:
        return "siliconflow"
    if "deepseek" in host:
        return "deepseek"
    if host == "api.openai.com" or host.endswith(".openai.com"):
        return "openai"
    if host in ("localhost", "127.0.0.1", "::1") and (port == 11434 or "11434" in base_url):
        return "ollama"
    return "custom"


def _baseline_endpoint(baseline: Settings) -> tuple[str, str]:
    provider = infer_provider(baseline.openai_base_url)
    fallback = PROVIDERS[provider]["base_url"]
    raw = baseline.openai_base_url or fallback
    try:
        return provider, normalize_base_url(raw, provider)
    except UserError:
        return provider, (raw or fallback).strip()


def _display_endpoint(base_url: str | None) -> str:
    if not base_url:
        return ""
    try:
        parts = urlsplit(base_url)
        host = parts.hostname or ""
        if parts.port is not None:
            host = f"{host}:{parts.port}"
        return f"{parts.scheme}://{host}{parts.path}"
    except ValueError:
        return base_url.split("?")[0].split("@")[-1]


def _load_override(path: Path) -> dict[str, Any] | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    provider = raw.get("provider")
    if not isinstance(provider, str) or provider not in PROVIDERS:
        return None
    try:
        base_url = normalize_base_url(raw.get("base_url"), provider)
        model = _validate_model(raw.get("model"))
    except UserError:
        return None
    api_key = raw.get("api_key")
    if api_key is not None and not isinstance(api_key, str):
        api_key = None
    api_key = api_key.strip() if isinstance(api_key, str) and api_key.strip() else None
    return {
        "provider": provider,
        "base_url": base_url,
        "model": model,
        "api_key": api_key,
        "inherit_env_key": raw.get("inherit_env_key") is True,
    }


def _write_override(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".web-settings-", dir=path.parent)
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(record, handle, ensure_ascii=False, indent=2)
        os.replace(temp_path, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    finally:
        if temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass


def reset_chat_override(path: Path | None = None) -> None:
    target = path or default_store_path()
    try:
        target.unlink()
    except FileNotFoundError:
        pass


def _resolve(
    baseline: Settings, path: Path | None = None
) -> tuple[str, str, str, str | None, str, dict[str, Any] | None]:
    target = path or default_store_path()
    env_provider, env_base = _baseline_endpoint(baseline)
    override = _load_override(target)
    if override is None:
        key = baseline.openai_api_key
        return (
            env_provider,
            env_base,
            baseline.openai_model or DEFAULT_OPENAI_MODEL,
            key,
            "env" if key else "none",
            None,
        )
    provider = override["provider"]
    base_url = override["base_url"]
    model = override["model"]
    if override["api_key"]:
        return provider, base_url, model, override["api_key"], "web", override
    if (
        override["inherit_env_key"]
        and (provider, base_url) == (env_provider, env_base)
        and baseline.openai_api_key
    ):
        return provider, base_url, model, baseline.openai_api_key, "env", override
    return provider, base_url, model, None, "none", override


def effective_chat_settings(
    baseline: Settings, path: Path | None = None
) -> tuple[Settings, dict[str, Any]]:
    provider, base_url, model, key, source, override = _resolve(baseline, path)
    effective_key = key
    if not effective_key and provider == "ollama":
        effective_key = "ollama"
    effective = replace(
        baseline,
        openai_api_key=effective_key,
        openai_base_url=base_url,
        openai_model=model,
    )
    meta = {
        "provider": provider,
        "base_url": base_url,
        "model": model,
        "key_configured": bool(key),
        "key_source": source if key else "none",
        "requires_key": PROVIDERS[provider]["requires_key"],
        "overridden": override is not None,
        "embedding_model": baseline.openai_embedding_model or "",
        "embedding_endpoint": _display_endpoint(baseline.openai_base_url),
        "providers": _providers_payload(),
        "version": APP_VERSION,
    }
    return effective, meta


def settings_payload(baseline: Settings, path: Path | None = None) -> dict[str, Any]:
    _, meta = effective_chat_settings(baseline, path)
    meta = dict(meta)
    meta["key_masked"] = KEY_MASK if meta["key_configured"] else ""
    return meta


def reveal_api_key(baseline: Settings, path: Path | None = None) -> str | None:
    _, _, _, key, _, _ = _resolve(baseline, path)
    return key


def _next_key_state(
    provider: str,
    base_url: str,
    baseline: Settings,
    path: Path,
    *,
    explicit_key: str,
    clear_key: bool,
) -> tuple[str | None, bool]:
    if explicit_key:
        return explicit_key, False
    if clear_key:
        return None, False
    env_provider, env_base = _baseline_endpoint(baseline)
    current_provider, current_base, _, _, _, override = _resolve(baseline, path)
    new_identity = (provider, base_url)
    current_identity = (current_provider, current_base)
    env_identity = (env_provider, env_base)
    if new_identity == current_identity:
        if override and override.get("api_key"):
            return override["api_key"], False
        if override and override.get("inherit_env_key"):
            return None, True
        if override is None:
            if new_identity == env_identity and baseline.openai_api_key:
                return None, True
            return None, False
        # 同地址下用户此前主动清空过密钥，继续保留清空状态。
        return None, False
    if new_identity == env_identity and baseline.openai_api_key:
        return None, True
    return None, False


def save_chat_config(
    data: dict[str, Any], baseline: Settings, path: Path | None = None
) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise UserError("请求格式无效。")
    provider = _validate_provider(data.get("provider"))
    base_url = normalize_base_url(data.get("base_url"), provider)
    model = _validate_model(data.get("model"))
    raw_key = data.get("api_key")
    if raw_key is not None and not isinstance(raw_key, str):
        raise UserError("API Key 必须是字符串。")
    explicit_key = raw_key.strip() if isinstance(raw_key, str) else ""
    if len(explicit_key) > 10000 or any(ord(ch) < 32 for ch in explicit_key):
        raise UserError("API Key 格式无效。")
    clear_key = data.get("clear_key") is True
    target = path or default_store_path()
    key, inherit = _next_key_state(
        provider,
        base_url,
        baseline,
        target,
        explicit_key=explicit_key,
        clear_key=clear_key,
    )
    _write_override(
        target,
        {
            "provider": provider,
            "base_url": base_url,
            "model": model,
            "api_key": key,
            "inherit_env_key": inherit,
        },
    )
    return settings_payload(baseline, target)


def validate_preferences(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise UserError("外观偏好必须是对象。")
    allowed = {"language", "theme", "accent", "fontSize", "toggles"}
    extra = set(raw) - allowed
    if extra:
        raise UserError("外观偏好包含不支持的字段。")
    if set(raw) != allowed:
        raise UserError("外观偏好缺少必要字段。")
    language = raw.get("language")
    theme = raw.get("theme")
    accent = raw.get("accent")
    font_size = raw.get("fontSize")
    toggles = raw.get("toggles")
    if not isinstance(language, str) or language not in LANGUAGES:
        raise UserError("系统语言取值无效，仅支持 zh-CN 或 en。")
    if not isinstance(theme, str) or theme not in THEMES:
        raise UserError("主题模式取值无效。")
    if not isinstance(accent, str) or accent not in ACCENTS:
        raise UserError("主题色取值无效。")
    if type(font_size) is not int or font_size not in FONT_SIZES:
        raise UserError("字号取值无效，仅支持 10、11、12、14、16、18。")
    if not isinstance(toggles, dict) or set(toggles) != TOGGLE_KEYS:
        raise UserError("界面开关字段不完整或包含未知字段。")
    if any(type(toggles[key]) is not bool for key in TOGGLE_KEYS):
        raise UserError("界面开关必须是布尔值。")
    return {
        "language": language,
        "theme": theme,
        "accent": accent,
        "fontSize": font_size,
        "toggles": {key: toggles[key] for key in sorted(TOGGLE_KEYS)},
    }


def validate_config(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise UserError("配置文件必须是 JSON 对象。")
    allowed = {"app", "version", "exportedAt", "preferences", "chat"}
    if set(raw) - allowed:
        raise UserError("配置文件包含不支持的字段。")
    if raw.get("app") != "zhike-ai":
        raise UserError("不是知课 AI 的配置文件。")
    if type(raw.get("version")) is not int or raw.get("version") != CONFIG_VERSION:
        raise UserError("配置文件版本不受支持。")
    if "exportedAt" in raw:
        exported = raw["exportedAt"]
        if not isinstance(exported, str) or len(exported) > 64:
            raise UserError("导出时间字段格式无效。")
    if "preferences" not in raw or "chat" not in raw:
        raise UserError("配置文件缺少 preferences 或 chat 字段。")
    preferences = validate_preferences(raw["preferences"])
    chat = raw["chat"]
    if not isinstance(chat, dict):
        raise UserError("模型配置必须是对象。")
    if set(chat) != {"provider", "baseUrl", "model"}:
        raise UserError("模型配置字段无效，仅允许 provider、baseUrl、model。")
    provider = _validate_provider(chat.get("provider"))
    base_url = normalize_base_url(chat.get("baseUrl"), provider)
    model = _validate_model(chat.get("model"))
    cleaned = {
        "app": "zhike-ai",
        "version": CONFIG_VERSION,
        "preferences": preferences,
        "chat": {"provider": provider, "baseUrl": base_url, "model": model},
    }
    if "exportedAt" in raw:
        cleaned["exportedAt"] = raw["exportedAt"]
    return cleaned


def build_export_config(
    preferences: Any, baseline: Settings, path: Path | None = None
) -> dict[str, Any]:
    prefs = validate_preferences(preferences)
    _, meta = effective_chat_settings(baseline, path)
    return {
        "app": "zhike-ai",
        "version": CONFIG_VERSION,
        "exportedAt": datetime.now(timezone.utc).isoformat(),
        "preferences": prefs,
        "chat": {
            "provider": meta["provider"],
            "baseUrl": meta["base_url"],
            "model": meta["model"],
        },
    }


def describe_config_import(
    raw: Any, baseline: Settings, path: Path | None = None
) -> dict[str, Any]:
    cleaned = validate_config(raw)
    provider, base_url, _, key, _, _ = _resolve(baseline, path)
    imported = cleaned["chat"]
    same = (provider, base_url) == (imported["provider"], imported["baseUrl"])
    return {
        "config": cleaned,
        "sameEndpoint": same,
        "keyWillBeCleared": bool(key) and not same,
    }


def import_config(
    raw: Any, baseline: Settings, path: Path | None = None
) -> dict[str, Any]:
    cleaned = validate_config(raw)
    chat = cleaned["chat"]
    target = path or default_store_path()
    key, inherit = _next_key_state(
        chat["provider"],
        chat["baseUrl"],
        baseline,
        target,
        explicit_key="",
        clear_key=False,
    )
    _write_override(
        target,
        {
            "provider": chat["provider"],
            "base_url": chat["baseUrl"],
            "model": chat["model"],
            "api_key": key,
            "inherit_env_key": inherit,
        },
    )
    return settings_payload(baseline, target)


def _resolve_probe(
    data: dict[str, Any],
    baseline: Settings,
    path: Path | None,
    *,
    require_model: bool,
) -> tuple[str, str, str | None, str | None]:
    if not isinstance(data, dict):
        raise UserError("请求格式无效。")
    provider = _validate_provider(data.get("provider"))
    base_url = normalize_base_url(data.get("base_url"), provider)
    model = _validate_model(data.get("model")) if require_model else None
    raw_key = data.get("api_key")
    if raw_key is not None and not isinstance(raw_key, str):
        raise UserError("API Key 必须是字符串。")
    explicit_key = raw_key.strip() if isinstance(raw_key, str) else ""
    if len(explicit_key) > 10000 or any(ord(ch) < 32 for ch in explicit_key):
        raise UserError("API Key 格式无效。")
    if explicit_key:
        key: str | None = explicit_key
    else:
        current_provider, current_base, _, current_key, _, _ = _resolve(baseline, path)
        key = current_key if (provider, base_url) == (current_provider, current_base) else None
    if PROVIDERS[provider]["requires_key"] and not key:
        raise UserError("请先填写 API Key。")
    return provider, base_url, model, key


def _headers(key: str | None) -> dict[str, str]:
    headers = {"Accept": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _is_loopback(base_url: str) -> bool:
    try:
        host = (urlsplit(base_url).hostname or "").lower()
    except ValueError:
        return False
    return host in ("127.0.0.1", "localhost", "::1")


def _probe_client(base_url: str, timeout: float) -> httpx.Client:
    # 本机模拟服务和 Ollama 不走系统代理，远端服务仍沿用环境代理设置。
    return httpx.Client(
        timeout=timeout,
        follow_redirects=False,
        trust_env=not _is_loopback(base_url),
    )


def _request_error(exc: Exception) -> UserError:
    if isinstance(exc, httpx.TimeoutException):
        return UserError("连接服务商超时，请检查地址、网络和超时设置。")
    if isinstance(exc, httpx.HTTPError):
        return UserError("无法连接模型服务，请检查接口地址和网络。")
    return UserError("请求模型服务失败，请检查配置后重试。")


def _status_error(status: int) -> UserError:
    if 300 <= status < 400:
        return UserError("服务商返回重定向，已停止请求以避免密钥泄露，请填写最终接口地址。")
    if status in (401, 403):
        return UserError("鉴权失败，请检查 API Key 是否正确。")
    if status == 404:
        return UserError("接口或模型不存在（HTTP 404），请检查 Base URL 和模型 ID。")
    if status == 429:
        return UserError("服务商限流或额度不足（HTTP 429），请稍后再试。")
    if status >= 500:
        return UserError(f"服务商暂时不可用（HTTP {status}）。")
    if status == 400:
        return UserError("请求被服务商拒绝（HTTP 400），请检查模型 ID 和接口参数。")
    return UserError(f"模型服务返回异常状态（HTTP {status}）。")


def _timeout(baseline: Settings) -> float:
    return max(1.0, min(float(baseline.llm_timeout), 15.0))


def _cache_digest(key: str | None) -> str:
    return hashlib.sha256((key or "").encode("utf-8")).hexdigest()[:16]


def _fetch_models_from_service(
    base_url: str, key: str | None, timeout: float
) -> list[str]:
    url = base_url.rstrip("/") + "/models"
    try:
        with _probe_client(base_url, timeout) as client:
            response = client.get(url, headers=_headers(key))
    except Exception as exc:
        raise _request_error(exc) from exc
    if response.status_code >= 300:
        raise _status_error(response.status_code)
    try:
        payload = response.json()
    except ValueError as exc:
        raise UserError("服务商返回的数据不是有效 JSON。") from exc
    if isinstance(payload, dict):
        items = payload.get("data")
        if items is None:
            items = payload.get("models")
    else:
        items = payload
    if not isinstance(items, list):
        raise UserError("服务商返回了无法识别的模型列表格式，可手动填写模型 ID。")
    models: list[str] = []
    seen: set[str] = set()
    for entry in items:
        if isinstance(entry, str):
            model = entry.strip()
        elif isinstance(entry, dict) and isinstance(entry.get("id"), str):
            model = entry["id"].strip()
        elif isinstance(entry, dict) and isinstance(entry.get("name"), str):
            model = entry["name"].strip()
        else:
            continue
        if model and model not in seen:
            seen.add(model)
            models.append(model)
    return models


def fetch_models(
    data: dict[str, Any],
    baseline: Settings,
    path: Path | None = None,
    *,
    use_cache: bool = True,
) -> dict[str, Any]:
    provider, base_url, _, key = _resolve_probe(data, baseline, path, require_model=False)
    cache_key = (provider, base_url, _cache_digest(key))
    now = time.monotonic()
    if use_cache:
        with _MODEL_LOCK:
            cached = _MODEL_CACHE.get(cache_key)
            if cached and now - cached[0] < MODEL_CACHE_TTL:
                return {"models": list(cached[1]), "cached": True}
    timeout = _timeout(baseline)
    with _MODEL_LOCK:
        if use_cache:
            cached = _MODEL_CACHE.get(cache_key)
            if cached and time.monotonic() - cached[0] < MODEL_CACHE_TTL:
                return {"models": list(cached[1]), "cached": True}
        models = _fetch_models_from_service(base_url, key, timeout)
        _MODEL_CACHE[cache_key] = (time.monotonic(), list(models))
    return {"models": models, "cached": False}


def test_connection(
    data: dict[str, Any], baseline: Settings, path: Path | None = None
) -> dict[str, Any]:
    provider, base_url, model, key = _resolve_probe(
        data, baseline, path, require_model=True
    )
    assert model is not None
    url = base_url.rstrip("/") + "/chat/completions"
    body = {
        "model": model,
        "messages": [{"role": "user", "content": "ping"}],
        "max_tokens": 1,
        "stream": False,
    }
    try:
        with _probe_client(base_url, _timeout(baseline)) as client:
            response = client.post(url, headers={**_headers(key), "Content-Type": "application/json"},
                                   json=body)
    except Exception as exc:
        raise _request_error(exc) from exc
    if response.status_code >= 300:
        raise _status_error(response.status_code)
    try:
        payload = response.json()
    except ValueError as exc:
        raise UserError("服务商返回的数据不是有效 JSON。") from exc
    choices = payload.get("choices") if isinstance(payload, dict) else None
    if not isinstance(choices, list) or not choices:
        raise UserError("模型响应格式异常，未返回对话结果。")
    return {
        "ok": True,
        "provider": provider,
        "model": model,
        "message": "连接成功，选中模型可以对话。",
    }


def check_api_status(baseline: Settings, path: Path | None = None) -> str:
    effective, meta = effective_chat_settings(baseline, path)
    if meta["requires_key"] and not meta["key_configured"]:
        raise UserError("API 服务未配置密钥，请前往「系统设置 · API 服务」完成配置。")
    result = fetch_models(
        {"provider": meta["provider"], "base_url": meta["base_url"]},
        baseline,
        path,
        use_cache=False,
    )
    count = len(result["models"])
    if count:
        return f"连接正常，获取到 {count} 个模型。"
    return "连接正常，但服务商未返回模型列表。"


def repository_url() -> str | None:
    """从本地 .git/config 读取 origin，仅输出无凭据的公开 GitHub 地址。"""
    config = PROJECT_ROOT / ".git" / "config"
    try:
        text = config.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    current = ""
    url: str | None = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            current = stripped[1:-1].strip()
            continue
        if re.fullmatch(r'remote\s+"?origin"?', current) and stripped.lower().startswith("url"):
            if "=" in stripped:
                url = stripped.split("=", 1)[1].strip()
    return _public_github_url(url)


def _public_github_url(url: str | None) -> str | None:
    if not url:
        return None
    text = url.strip()
    if "://" in text:
        try:
            parts = urlsplit(text)
        except ValueError:
            return None
        if parts.scheme.lower() not in ("https", "http", "ssh", "git"):
            return None
        host = (parts.hostname or "").lower()
        path = parts.path
    elif text.startswith("git@") and ":" in text:
        host, path = text[4:].split(":", 1)
        host = host.lower()
    else:
        return None
    if host not in ("github.com", "www.github.com"):
        return None
    path = path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    segments = [segment for segment in path.split("/") if segment]
    if len(segments) != 2:
        return None
    owner, repo = segments
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", owner) or not re.fullmatch(r"[A-Za-z0-9_.-]+", repo):
        return None
    if owner in (".", "..") or repo in (".", ".."):
        return None
    return f"https://github.com/{owner}/{repo}"
