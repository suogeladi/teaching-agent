"""一次嵌入五道新题，同一批候选分别送入原策略和新策略。"""
import argparse
import json
from pathlib import Path

from config import load_settings
from examples.day4 import DEFAULT, answer, baseline, retrieve, select
from runtime_errors import run_cli

QUESTIONS = [
    ("列表用负数下标 -1 会取到哪一项？", {0}),
    ("把 scores.append(95) 的返回值赋给 scores 会怎样？", {1}),
    ("用 extend 追加两个分数时会嵌套列表吗？", {2}),
    ("给学号建索引对写入成本有什么影响？", {3}),
    ("Python 列表的 sort() 如何按倒序排序？", set()),
]


def evaluate(results):
    rows = []
    for (question, expected), hits in zip(QUESTIONS, results, strict=True):
        row = {"question": question, "expected": sorted(expected),
               "scores": [[h["id"], round(h["distance"], 4)] for h in hits]}
        for name, policy in [("before", baseline), ("after", select)]:
            ids = [h["id"] for h in policy(question, hits)]
            row[name] = ids
            row[name + "_ok"] = expected.issubset(ids) if expected else not ids
        rows.append(row)
    return rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--answers", action="store_true", help="额外抽查前两题的真实模型回答")
    args = cli.parse_args()
    settings = load_settings()
    hits = retrieve(settings, DEFAULT, [q for q, _ in QUESTIONS])
    rows = evaluate(hits)
    if args.answers:
        for i in (0, 1):
            rows[i]["answer"] = answer(settings, rows[i]["question"], hits[i])
    record = {"collection": DEFAULT, "model": settings.openai_embedding_model, "cases": rows}
    path = Path(__file__).resolve().parents[1] / "docs/第九天召回实测.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    for key in ("before", "after"):
        print(key, sum(r[key + "_ok"] for r in rows), "/", len(rows))
    print(path)


if __name__ == "__main__":
    run_cli(main)
