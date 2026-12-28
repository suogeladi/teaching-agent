"""聊天附件的本地检索。页码从 1 开始，偏移量相对于当前页。"""
import math
import re
from collections import Counter

from runtime_errors import UserError

PAGE = re.compile(r"第\s*(\d+)\s*页|\bpage\s*(\d+)\b|最后一页|末页|首页", re.I)
WINDOW = 1100
OVERLAP = 120


def _terms(text):
    """中文取相邻双字，英文、数字和代码标识符按词匹配。"""
    for word in re.findall(r"[一-鿿]+|[a-z0-9_]+", text.lower()):
        if len(word) > 1 and "一" <= word[0] <= "鿿":
            for i in range(len(word) - 1):
                yield word[i:i+2]
        else:
            yield word


def _passages(item, pages):
    for number, page in enumerate(item["text"].split("\f"), 1):
        if pages and number not in pages:
            continue
        for start in range(0, len(page), WINDOW - OVERLAP):
            part = page[start:start + WINDOW]
            if part.strip():
                yield dict(source=item["name"], page=number, start_index=start, text=part)
            if start + WINDOW >= len(page):
                break


def retrieve_files(items, question, limit=5, *, search=False):
    """指定页优先。普通查询优先稀有词，概览问题在全文均匀取样。"""
    requested = list(PAGE.finditer(question))
    query = PAGE.sub(" ", question)
    terms = set(_terms(query))
    chunks = []
    hits = []
    frequency = Counter()
    for item in items:
        if not item.get("text"):
            continue
        pages = set()
        for match in requested:
            number = match[1] or match[2]
            if number:
                pages.add(int(number))
            else:
                pages.add(1 if match[0] == "首页" else item["text"].count("\f") + 1)
        for part in _passages(item, pages):
            chunks.append(part)
            matches = terms.intersection(_terms(part["text"]))
            hits.append(matches)
            frequency.update(matches)
    if requested and items and not chunks:
        raise UserError("附件中没有指定页的可读文字，请核对页码或扫描清晰度。")
    count = len(chunks)
    if not search or not terms:
        if count <= limit:
            return chunks
        if not frequency or re.search(r"全文概括|概括全文|总结全文|整篇|整份|全文摘要", query):
            return [chunks[round(i * (count - 1) / max(1, limit - 1))] for i in range(limit)]
    # 明确请求检索时只返回命中段落，避免用抽样片段充当搜索结果。
    weights = {term: math.log((count + 1) / n) for term, n in frequency.items()}
    scores = [sum(weights[word] for word in match) for match in hits]
    ranked = sorted(range(count), key=scores.__getitem__, reverse=True)
    return [chunks[i] for i in ranked[:limit] if scores[i] > 0]
