"""teaching-agent 入口：不交 Key 也能看到清晰提示的最小 LLM 调用示例。"""

from __future__ import annotations

from config import ConfigurationError, load_settings
from llm import ask_question
from runtime_errors import hint

SAMPLE_QUESTION = (
    "请用通俗易懂的语言解释什么是面向对象编程，并举一个 Python 示例。"
)


def main() -> int:
    print("AI 教学助手 - 最小 LLM 调用示例")
    print("=" * 36)
    print(f"问题：{SAMPLE_QUESTION}\n")

    try:
        settings = load_settings()
        print(f"正在调用模型：{settings.openai_model} ...")
        answer = ask_question(SAMPLE_QUESTION, settings)
    except ConfigurationError as exc:
        print(f"[配置提示] {exc}")
        print("其余离线示例和测试仍可运行，例如：")
        print(r"  .\.venv\Scripts\python.exe examples\prompt_demo.py")
        return 2
    except Exception as exc:  # 网络、鉴权或额度问题的统一中文兜底
        print(f"[调用失败] {hint(exc)}")
        print("请检查 OPENAI_API_KEY、OPENAI_BASE_URL、OPENAI_MODEL、网络和额度后重试。")
        return 1

    print("模型回复：")
    print(answer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
