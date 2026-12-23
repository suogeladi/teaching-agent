"""演示 PromptTemplate、ChatPromptTemplate 与 LCEL 管道。

默认不访问网络，仅打印格式化后的提示词，因此没有 API Key 也能运行。
传入 --invoke 时，才会通过真实大模型执行 LCEL 管道。
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

if __package__ in (None, ""):
    # 直接运行 examples/ 下的脚本时，把项目根目录加入导入路径。
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import ConfigurationError, load_settings
from llm import ask_with_teaching_prompt
from prompts import (
    DEFAULT_PROMPT_INPUTS,
    OUTPUT_SECTIONS,
    build_chat_prompt,
    build_prompt_template,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="演示变量化教学提示词模板")
    parser.add_argument(
        "--invoke",
        action="store_true",
        help="使用 .env 中的大模型配置真实执行 LCEL 管道（需要有效 API Key）",
    )
    args = parser.parse_args(argv)

    print("输入变量：")
    for key, value in DEFAULT_PROMPT_INPUTS.items():
        print(f"  {key} = {value}")
    print("回答要求的五个部分：" + "、".join(OUTPUT_SECTIONS))

    print("\n=== ChatPromptTemplate 格式化后的消息 ===")
    for message in build_chat_prompt().format_messages(**DEFAULT_PROMPT_INPUTS):
        print(f"[{message.type}]\n{message.content}\n")

    print("=== PromptTemplate 格式化后的完整提示词 ===")
    print(build_prompt_template().format(**DEFAULT_PROMPT_INPUTS))

    if not args.invoke:
        print("\n离线格式化完成。加 --invoke 可通过真实大模型执行 LCEL 管道。")
        return 0

    try:
        settings = load_settings()
        print(f"\n=== 正在通过 LCEL 管道调用模型：{settings.openai_model} ===")
        answer = ask_with_teaching_prompt(settings, DEFAULT_PROMPT_INPUTS)
    except ConfigurationError as exc:
        print(f"[配置提示] {exc}")
        return 2
    except Exception as exc:
        print(f"[调用失败] {type(exc).__name__}: {exc}")
        return 1

    print("模型回复：")
    print(answer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
