"""展示 ChatOpenAI 的初始化、invoke() 调用和基本异常处理。"""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    # 直接运行 examples/ 下的脚本时，把项目根目录加入导入路径。
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langchain_core.messages import HumanMessage, SystemMessage

from config import ConfigurationError, load_settings
from llm import (
    MINIMAL_SYSTEM_MESSAGE,
    create_chat_model,
    extract_response_text,
)

DEMO_QUESTION = "请用一句话解释什么是 Prompt Template（提示词模板）。"


def main() -> int:
    try:
        settings = load_settings()
        model = create_chat_model(settings)
        response = model.invoke(
            [
                SystemMessage(content=MINIMAL_SYSTEM_MESSAGE),
                HumanMessage(content=DEMO_QUESTION),
            ]
        )
        answer = extract_response_text(response)
        if not answer:
            raise RuntimeError("模型返回了空内容，请稍后重试。")
    except ConfigurationError as exc:
        print(f"[配置提示] {exc}")
        return 2
    except Exception as exc:
        print(f"[调用失败] {type(exc).__name__}: {exc}")
        return 1

    print(f"问题：{DEMO_QUESTION}\n")
    print(f"模型回复：\n{answer}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
