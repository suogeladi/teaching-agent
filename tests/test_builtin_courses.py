import os
from collections import Counter
from unittest.mock import Mock

import pytest

import builtin_library as courses
import course_import


@pytest.fixture(scope="module")
def snapshot():
    return course_import.snapshot()


@pytest.fixture(autouse=True)
def course_backend(monkeypatch, snapshot):
    if os.getenv("TEACHING_TEST_MILVUS") == "1":
        return

    def rows(base, file="", fields=None):
        return [row for row in snapshot if (not file or row["file"] == file)
                and (base == courses.ALL or courses.GROUPS[base] == row["course"] or
                     (base == "builtin_plans" and courses.is_plan(row["course"], row["kind"])))]

    monkeypatch.setattr(courses, "rows", rows)
    monkeypatch.setattr(courses, "candidates",
                        lambda base, query, question: ([courses.entity(r) for r in rows(base)], []))


def test_snapshot_and_database_views(snapshot):
    assert len(snapshot) == 3608
    assert all(row["course"] in courses.GROUPS.values() for row in snapshot)
    assert any(row["course"] == "数据结构" for row in snapshot)
    assert courses.entries("builtin_ds")[0]["base"] == "builtin_ds"
    assert all(part["course"] == "数据结构" for part in courses.chunks_for("builtin_ds"))
    assert len({row["id"] for row in snapshot}) == len(snapshot)
    assert len(courses.entries(courses.ALL)) == 464
    assert len(courses.entries("builtin_plans")) == 80
    assert len(courses.chunks_for(courses.ALL)) == len(snapshot)
    assert courses.chunks_for("builtin_os", "core/os/02-notes.md")
    assert not courses.chunks_for("builtin_net", "core/os/02-notes.md")
    assert not courses.chunks_for(courses.ALL, 'x" or id >= 0 or file == "x')


def test_short_titles_and_complete_types(snapshot):
    docs = {r["file"]: r for r in snapshot}
    assert all(r["source"].strip() and " · " not in r["source"] and r["kind"] for r in snapshot)
    assert Counter(r["kind"] for r in docs.values()) == {
        "教材": 224, "练习": 84, "教案": 80, "讲义": 56, "实验": 12, "参考答案": 8,
    }
    pair = [r for r in docs.values() if r["source"] == "栈与括号匹配"]
    assert {r["kind"] for r in pair} == {"教案", "讲义"}
    assert len({courses.display_title(r) for r in pair}) == 2


def test_import_never_replaces_existing_collection(monkeypatch):
    client = Mock()
    client.has_collection.return_value = True
    monkeypatch.setattr(course_import, "snapshot", lambda: pytest.fail("unexpected file read"))
    course_import.migrate(client)
    assert [call[0] for call in client.method_calls] == ["has_collection"]


def test_database_edits_visible_without_restart(monkeypatch):
    row = dict(id=1, file="db.md", course="操作系统", kind="", url="", source="标题",
               page=1, start_index=0, text="初稿")
    monkeypatch.setattr(courses, "rows", lambda *args, **kwargs: [row.copy()])
    doc = courses.entries(courses.ALL)[0]
    assert courses.reading_text(doc) == "初稿"
    row.update(source="新标题", text="修订稿")
    assert courses.entries(courses.ALL)[0]["source"] == "新标题"
    assert courses.reading_text(doc) == "修订稿"


def test_course_catalog_and_lesson_scopes():
    docs = courses.entries(courses.ALL)
    assert len({d["file"] for d in docs}) == len(docs)
    assert len({d["source"] for d in docs}) == len(docs)
    for doc in docs:
        assert doc["base"] in courses.GROUPS
        assert courses.reading_text(doc).strip()
    plans = courses.entries("builtin_plans")
    for doc in docs:
        if doc.get("kind") == "教案":
            assert doc in plans and doc in courses.entries(doc["base"])
            assert courses.lookup("builtin_plans", doc["source"])[0]["entity"]["source"] == doc["source"]


def test_course_retrieval():
    for base, question, title in [
        (courses.ALL, "TCP 三次握手教案", "教案 · 计算机网络"),
        ("builtin_os", "死锁的四个必要条件", "讲义 · 操作系统 · 死锁"),
        ("builtin_rcore", "信号量", "信号量机制"),
        ("builtin_plans", "Python 列表 append", "Python 列表 append"),
    ]:
        first = courses.lookup(base, question)[0]["entity"]
        assert title in first["source"]


def test_generic_matches_do_not_count_as_course_evidence():
    for question in ("法国大革命的起因有哪些？", "根据教材解释海水为什么是咸的？",
                     "怎样区分唐诗里的绝句和律诗？", "宋朝的科举制度如何选拔人才？"):
        assert not courses.lookup(courses.ALL, question)


def test_short_queries_keep_the_subject():
    for question, term in (("根据教材解释栈的特点", "栈"), ("根据教材说明 append 的作用", "append")):
        hits = courses.lookup(courses.ALL, question)
        assert hits and term in hits[0]["entity"]["text"].lower()


def test_semantic_search_does_not_require_word_overlap(monkeypatch):
    row = dict(id=1, file="os.md", source="死锁", course="操作系统", page=1, start_index=0,
               text="循环等待是必要条件之一。", is_plan=False)
    question = "双方各自占着资源，谁都不肯先松手"
    assert not set(courses.terms(question)) & set(courses.terms(row["source"] + row["text"]))
    monkeypatch.setattr(courses, "candidates", lambda *args: ([], [(row, 0.81)]))
    hit, = courses.lookup(courses.ALL, question)
    assert hit["entity"]["source"] == "死锁" and hit["entity"]["semantic_score"] == 0.81


def test_semantic_hits_merge_with_keywords_without_duplicates(monkeypatch):
    row = dict(id=1, file="os.md", source="线程死锁", course="操作系统", page=1, start_index=0,
               text="死锁的四个必要条件。", is_plan=False)
    monkeypatch.setattr(courses, "candidates", lambda *args: ([row], [(row, 0.85)]))
    hit, = courses.lookup(courses.ALL, "死锁的四个必要条件")
    assert hit["entity"]["retrieval"] == "hybrid"
    monkeypatch.setattr(courses, "candidates", lambda *args: ([], [(row, 0.1)]))
    assert not courses.lookup(courses.ALL, "家里怎样种植郁金香？")


def test_long_chapters_cannot_crowd_out_other_courses():
    def part(key, file, course="系统实践"):
        return dict(id=key, file=file, course=course)

    dense = [(part(i, "lock"), 0.8) for i in range(6)]
    dense.extend((part(i, str(i)), 0.79) for i in range(6, 9))
    dense.append((part(9, "deadlock", "操作系统"), 0.78))
    hits = courses.fuse([part(12, "lock")], dense)
    assert [h["id"] for h in hits] == [0, 9, 6, 7]
    assert hits[0]["entity"]["retrieval"] == "hybrid"
    assert hits[1]["entity"]["retrieval"] == "semantic"


def test_semantic_matches_must_be_close_and_above_threshold():
    first = dict(id=1, file="first", course="数学")
    distant = dict(id=2, file="second", course="网络")
    assert not courses.fuse([], [(first, 0.52)])
    hit, = courses.fuse([], [(first, 0.8), (distant, 0.6)])
    assert hit["id"] == 1
