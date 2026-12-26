"""Course views and retrieval backed by the managed Milvus collection."""
import json
import logging
import math
import re
from collections import Counter, defaultdict
from contextlib import closing

import httpx
from pymilvus.exceptions import MilvusException

import course_vectors
from course_import import COLLECTION as ALL, GROUPS, connect

COURSE_IDS = {name: uid for uid, name in GROUPS.items()}
META = ["id", "course", "source", "file", "url", "kind"]
FIELDS = META + ["page", "start_index", "text"]
MIN_COSINE = 0.55
COSINE_MARGIN = 0.05
RRF_K = 5


def records():
    try:
        docs = entries(ALL)
    except MilvusException:
        # Keep chats, documents and diagnostics accessible during an outage.
        docs = []
    counts = Counter(d["base"] for d in docs)
    counts[ALL] = len(docs)
    counts["builtin_plans"] = sum(is_plan(d["base"], d.get("kind")) for d in docs)
    return [dict(id=k, kind="base", name=v, updated=0, count=counts[k]) for k, v in GROUPS.items()]


def is_plan(course, kind):
    return course in ("builtin_plans", GROUPS["builtin_plans"]) or kind == "教案"


def scope(base, file=""):
    conditions = []
    if base != ALL:
        # Existing installations may still have course IDs in Milvus.
        values = json.dumps([GROUPS.get(base, base), base], ensure_ascii=False)
        match = f"course in {values}"
        conditions.append(f'({match} or kind == "教案")' if base == "builtin_plans" else match)
    if file:
        conditions.append("file == " + json.dumps(file, ensure_ascii=False))
    return " and ".join(conditions)


def rows(base, file="", fields=FIELDS):
    with closing(connect()) as client:
        with closing(client.query_iterator(collection_name=ALL, filter=scope(base, file),
                                           output_fields=fields, batch_size=512,
                                           consistency_level="Strong")) as it:
            result = []
            while batch := it.next():
                result.extend(batch)
    return sorted(result, key=lambda row: row["id"])


def display_title(row):
    """Keep citations distinct even when a lesson and handout share a title."""
    title, kind, course = row["source"], row["kind"], row["course"]
    if not kind or title.startswith((kind + " · ", course + " · ")):
        return title
    if course == GROUPS["builtin_plans"]:
        return f"{kind} · {title}"
    return f"{kind} · {course} · {title}"


def entries(base):
    docs = {}
    for row in rows(base, fields=META):
        doc = dict(base=COURSE_IDS.get(row["course"], row["course"]), source=display_title(row),
                   file=row["file"], url=row["url"] or None)
        if row["kind"]:
            doc["kind"] = row["kind"]
        docs.setdefault(row["file"], doc)
    return list(docs.values())


def entity(row):
    return dict(id=row["id"], file=row["file"], source=display_title(row),
                page=row["page"], start_index=row["start_index"],
                text=row["text"], url=row["url"] or None, course=row["course"],
                is_plan=is_plan(row["course"], row["kind"]))


def chunks_for(base, file=""):
    parts = rows(base, file)
    parts.sort(key=lambda row: (row["file"], row["page"], row["start_index"]))
    return [entity(row) for row in parts]


def reading_text(doc):
    return "".join(part["text"] for part in chunks_for(doc["base"], doc["file"]))


def candidates(base, query, question):
    condition = scope(base)
    with closing(connect()) as client:
        hits = client.search(collection_name=ALL, anns_field="bm25", data=[query],
                             filter=condition, limit=256, output_fields=FIELDS,
                             consistency_level="Strong")[0]
        try:
            dense = course_vectors.search(client, question, condition, FIELDS)
        except (httpx.HTTPError, MilvusException, ValueError) as exc:
            logging.getLogger(__name__).warning("语义检索不可用，使用关键词检索：%s", type(exc).__name__)
            dense = []
    return [entity(h["entity"]) for h in hits], [(entity(r), score) for r, score in dense]


def terms(text):
    for word in re.findall(r"[a-z][\w.+#-]*|[一-鿿]+", text.lower(), re.ASCII):
        if word[0].isascii():
            yield word.rstrip("-.")
        else:
            yield from (word[i:i+2] for i in range(len(word)-1))


def index(parts):
    postings = defaultdict(list)
    for i, part in enumerate(parts):
        title = set(terms(part["source"]))
        counts = Counter(terms(part["text"].split("**免责声明")[0]))
        for token in counts.keys() | title:
            tf = counts[token]
            postings[token].append((i, tf * 2.2 / (tf + 1.2) + 1.6 * (token in title)))
    return postings


def keyword_matches(base, question, query, parts):
    tokens = set(terms(query)) - {"课程", "讲义", "试卷", "区别", "作用", "可以", "使用", "方法"}
    single_char = bool(re.fullmatch("[一-鿿]", query))
    if single_char:
        tokens.add(query)
    if not tokens:
        return []
    # 中文双字切词会漏掉“栈”等独立的单字主题。
    if single_char:
        postings = {query: [(i, 3 if query in p["source"] else 1)
                            for i, p in enumerate(parts) if query in p["text"]]}
    else:
        postings = index(parts)
    scores = Counter()
    languages = tokens & {"python", "java", "javascript", "golang", "rust", "c++"}
    evidence = defaultdict(set)
    for token in sorted(tokens):
        group = postings.get(token, ())
        weight = 1 + math.log((len(parts)+1)/(len(group)+1))
        for i, value in group:
            scores[i] += weight * value
            evidence[i].add(token)
    for i in scores:
        if "教案" in question or "教学设计" in question:
            if parts[i]["is_plan"]:
                scores[i] *= 3
        elif base != "builtin_plans" and parts[i]["is_plan"]:
            scores[i] *= .65
    # 按完整问题设门槛，避免陌生主题只靠一两个泛词命中。选定课程后放宽长问题。
    required = min(len(tokens), 2)
    if base == ALL:
        required = max(required, min(4, math.ceil(len(tokens) / 3)))
    scores = Counter({i: s for i, s in scores.items()
                      if len(evidence[i]) >= required and languages <= evidence[i]})
    if not scores:
        return []
    top = max(scores.values())
    floor = 0 if len(tokens) == 1 else 3.0
    hits = []
    for i, score in scores.most_common():
        if score < max(floor, top * .38):
            break
        if not any(t in parts[i]["text"].lower() for t in tokens):
            continue
        hits.append(parts[i])
        if len(hits) == 12:
            break
    return hits


def fuse(keywords, dense):
    """按篇目融合两路名次。同一篇只计一次，展示最相关的原文片段。"""
    lexical, semantic = {}, {}
    for part in keywords:
        lexical.setdefault(part["file"], dict(part, retrieval="keyword"))
    # 屏蔽低相似度结果。第一名很明确时，进一步排除与它差距较大的片段。
    cutoff = max(MIN_COSINE, dense[0][1] - COSINE_MARGIN) if dense else MIN_COSINE
    for part, similarity in dense:
        if similarity < cutoff:
            break
        key = part["file"]
        method = "hybrid" if key in lexical else "semantic"
        semantic.setdefault(key, dict(part, retrieval=method, semantic_score=similarity))

    scores = Counter()
    for channel in (semantic, lexical):
        for rank, key in enumerate(channel, 1):
            scores[key] += 1 / (RRF_K + rank)

    # 保留首选结果，再优先展示语义接近的其他课程，避免长教材挤占全部名额。
    first, rest, seen = [], [], set()
    for key, score in scores.most_common():
        part = semantic.get(key) or lexical[key]
        hit = dict(id=part["id"], entity=part, distance=score, local=True)
        if not first or (key in semantic and part["course"] not in seen):
            first.append(hit)
            seen.add(part["course"])
        else:
            rest.append(hit)
    return (first + rest)[:4]


def lookup(base, question):
    if not question.strip() or re.search(r"(今天|明天|现在|实时).{0,4}(天气|气温|股价)", question):
        return []
    query = re.sub(
        r"请帮我|请问|是什么|如何(?:分析)?|什么是|怎么|怎样|解释(?:一下)?|给我|生成一份|一节课|"
        r"教学设计|教案|为什么|资料|有什么|有哪些|根据|教材|介绍|讲解|讲讲|简述|说明|"
        r"的(?:特点|作用|区别)?|主要|过程中", " ", question,
    ).strip(" ，。？?!！")
    parts, dense = candidates(base, query or question, question)
    return fuse(keyword_matches(base, question, query, parts), dense)

