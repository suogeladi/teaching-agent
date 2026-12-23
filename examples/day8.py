"""只转换现有 Markdown，无需模型或数据库。"""
import argparse
from runtime_errors import UserError
from pathlib import Path

from generator.word import export


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("files", nargs="+", type=Path)
    args = cli.parse_args()
    for path in args.files:
        if path.suffix.lower() != ".md":
            cli.error("请指定 .md 文件")
        destination = path.with_suffix(".docx")
        export(path.read_text(encoding="utf-8-sig"), destination)
        print(destination)


if __name__ == "__main__":
    from runtime_errors import run_cli
    run_cli(main)
