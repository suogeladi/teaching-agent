import os
from unittest.mock import Mock

import httpx
import pytest

import builtin_library as library
import course_vectors as vectors


def chunk(key, text):
    return dict(id=key, file="sync.md", course="操作系统", kind="讲义", source="进程同步", text=text)


def test_sync_only_changes_derived_vectors(monkeypatch):
    client = Mock()
    client.describe_collection.return_value = {"description": vectors.DESCRIPTION}
    keep, edited = chunk(1, "临界区"), chunk(2, "修改后的内容")
    stored = [dict(id=1, fingerprint=vectors.fingerprint(keep)),
              dict(id=2, fingerprint="old"), dict(id=3, fingerprint="deleted")]
    monkeypatch.setattr(vectors, "read_rows",
                        lambda c, name, fields: [keep, edited] if name == vectors.COLLECTION else stored)
    embed = Mock(return_value=[[0.1, 0.2]])
    monkeypatch.setattr(vectors, "embed", embed)
    assert vectors.sync(client) == {"total": 2, "updated": 1, "removed": 1}
    embed.assert_called_once_with([vectors.passage(edited)])
    write = client.upsert.call_args.kwargs
    assert write["collection_name"] == vectors.INDEX != vectors.COLLECTION
    row, = write["data"]
    assert row["id"] == 2 and row["fingerprint"] == vectors.fingerprint(edited)
    assert "text" not in row and row["embedding"] == [0.1, 0.2]
    client.delete.assert_called_once_with(collection_name=vectors.INDEX, ids=[3])


def test_semantic_candidates_use_current_text_and_course(monkeypatch):
    client = Mock()
    query = "双方各占一件东西，一直等对方先放手"
    embed = Mock(return_value=[[0.5, 0.5]])
    monkeypatch.setattr(vectors, "embed", embed)
    rows = [chunk(1, "死锁"), chunk(2, "原先内容"), chunk(3, "已删除")]
    client.search.return_value = [[dict(id=r["id"], distance=0.8,
                                       entity={"fingerprint": vectors.fingerprint(r)}) for r in rows]]
    client.query.return_value = [rows[0], chunk(2, "已经编辑")]
    scope = 'course in ["操作系统"]'
    result = vectors.search(client, query, scope, ["id", "course", "kind", "source", "text"])
    embed.assert_called_once_with([query])
    params = client.search.call_args.kwargs
    assert params["anns_field"] == "embedding" and params["data"] == [[0.5, 0.5]]
    assert params["filter"] == scope and params["collection_name"] == vectors.INDEX
    assert client.query.call_args.kwargs["collection_name"] == vectors.COLLECTION
    assert result == [(rows[0], 0.8)]


@pytest.mark.parametrize("body", [{}, {"embeddings": [None]}, {"embeddings": [[0.1]]}])
def test_bad_embeddings_never_reach_milvus(monkeypatch, body):
    response = Mock()
    response.json.return_value = body
    monkeypatch.setattr(vectors.httpx, "post", Mock(return_value=response))
    with pytest.raises(ValueError, match="维度"):
        vectors.embed(["教材切片"])


def test_ollama_unavailable_preserves_keyword_search(monkeypatch):
    client = Mock()
    row = dict(chunk(8, "死锁的四个必要条件"), page=1, start_index=0, url="")
    client.search.return_value = [[{"entity": row}]]
    monkeypatch.setattr(library, "connect", lambda: client)
    monkeypatch.setattr(vectors, "embed", Mock(side_effect=httpx.ConnectError("offline")))
    hit, = library.lookup("builtin_os", "死锁的四个必要条件")
    assert hit["entity"]["retrieval"] == "keyword"
    assert "semantic_score" not in hit["entity"]
    assert client.search.call_args.kwargs["anns_field"] == "bm25"


def test_repeat_sync_leaves_matching_rows_untouched(monkeypatch):
    client = Mock()
    client.describe_collection.return_value = {"description": vectors.DESCRIPTION}
    row = chunk(1, "进程同步")
    stored = {"id": 1, "fingerprint": vectors.fingerprint(row)}
    monkeypatch.setattr(vectors, "read_rows", Mock(side_effect=[[row], [stored]]))
    monkeypatch.setattr(vectors, "embed", lambda _: pytest.fail("不应重复计算"))
    assert vectors.sync(client) == {"total": 1, "updated": 0, "removed": 0}
    client.upsert.assert_not_called()
    client.delete.assert_not_called()


@pytest.mark.skipif(os.getenv("TEACHING_TEST_SEMANTIC") != "1", reason="需要本机 BGE-M3 和内置教材索引")
@pytest.mark.parametrize(("question", "title"), [
    ("学两门课的人被重复算了，统计至少选一门的人数该怎么扣掉重复的？", "集合与容斥原理"),
    ("为什么八位有符号数 100 加 40 反而变成负数？", "二进制补码与溢出"),
    ("两个线程各拿一把锁，互相等对方释放，怎么避免一直卡住？", "死锁的四个必要条件"),
    ("在 Python 里我想把另一个列表中的元素挨个加到末尾，不想出现嵌套，应该选哪个方法？", "Python 列表 append 和 extend"),
])
def test_live_semantic_retrieval(question, title):
    results = [hit["entity"] for hit in library.lookup(library.ALL, question)]
    assert any(title in r["source"] and "semantic_score" in r for r in results), [
        r["source"] for r in results
    ]
