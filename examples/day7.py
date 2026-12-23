"""检索、规划大纲、逐章生成、导出三套教学材料。"""
import argparse
from runtime_errors import UserError
import asyncio
import json
import re
from pathlib import Path

from generator.pipeline import build
from generator.word import export


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("topic")
    cli.add_argument("--chapters", type=int, choices=range(2, 7), default=2)
    cli.add_argument("--web", type=Path, help="已核实的网络来源 JSON")
    cli.add_argument("--out", type=Path, default=Path("outputs"))
    cli.add_argument("--resume", action="store_true", help="保存和复用已验证的章节")
    args = cli.parse_args()
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", args.topic.strip())[:70]
    if not stem:
        cli.error("请提供主题。")
    web = json.loads(args.web.read_text(encoding="utf-8-sig")) if args.web else []
    cache = Path(".tmp/day7") if args.resume else None
    output = asyncio.run(build(args.topic, args.chapters, web, cache))
    args.out.mkdir(parents=True, exist_ok=True)
    for kind, text in output.items():
        path = args.out / f"{stem}{kind}.md"
        path.write_text(text, encoding="utf-8")
        export(text, path.with_suffix(".docx"))
        print(path, path.with_suffix(".docx"))


if __name__ == "__main__":
    from runtime_errors import run_cli
    run_cli(main)
