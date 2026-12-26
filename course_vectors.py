"""从 Milvus 中的教材增量构建本地 BGE-M3 语义索引。"""
from __future__ import annotations

import hashlib
from contextlib import closing
from itertools import batched

import httpx
from pymilvus import DataType

from course_import import COLLECTION, connect

INDEX = "builtin_courses_vectors"
MODEL = "bge-m3"
DIMENSION = 1024
DESCRIPTION = "内置教材语义索引（本机 BGE-M3）。只在 builtin_courses 编辑原文，再运行 course_vectors.py 同步。"
EMBED_URL = "http://127.0.0.1:11434/api/embed"


def passage(row):
    return f"{row['course']} · {row['kind']} · {row['source']}\n{row['text']}"


def fingerprint(row):
    return hashlib.sha256(passage(row).encode("utf-8")).hexdigest()


def embed(texts):
    """索引和查询共用同一个本机模型，不发送聊天服务的密钥。"""
    response = httpx.post(
        EMBED_URL, json={"model": MODEL, "input": texts, "truncate": False},
        timeout=httpx.Timeout(90, connect=2), trust_env=False,
    )
    response.raise_for_status()
    body = response.json()
    vectors = body.get("embeddings") if isinstance(body, dict) else None
    if not isinstance(vectors, list) or len(vectors) != len(texts) or any(
        not isinstance(v, list) or len(v) != DIMENSION for v in vectors
    ):
        raise ValueError("BGE-M3 返回的向量数量或维度异常。")
    return vectors


def create_index(client):
    schema = client.create_schema(auto_id=False, enable_dynamic_field=False, description=DESCRIPTION)
    schema.add_field("id", DataType.INT64, is_primary=True, description="对应 builtin_courses 的切片编号")
    schema.add_field("course", DataType.VARCHAR, max_length=1024, description="用于限定检索课程")
    schema.add_field("kind", DataType.VARCHAR, max_length=1024, description="用于筛选教案等资料类型")
    schema.add_field("fingerprint", DataType.VARCHAR, max_length=64, description="校验标题、课程、类型和正文是否变更")
    schema.add_field("embedding", DataType.FLOAT_VECTOR, dim=DIMENSION, description="BGE-M3 教材语义向量")
    indexes = client.prepare_index_params()
    indexes.add_index(field_name="embedding", index_type="FLAT", metric_type="COSINE")
    client.create_collection(collection_name=INDEX, schema=schema, index_params=indexes, timeout=60)


def read_rows(client, name, fields):
    with closing(client.query_iterator(collection_name=name, output_fields=fields,
                                       batch_size=512, consistency_level="Strong")) as it:
        while batch := it.next():
            yield from batch


def search(client, question, scope, fields):
    """独立搜索语义向量，再按主键取原文。过滤 Attu 中已改动或删除的记录。"""
    if not client.has_collection(INDEX):
        return []
    hits = client.search(
        collection_name=INDEX, anns_field="embedding", data=embed([question]),
        filter=scope, limit=24, output_fields=["fingerprint"], consistency_level="Strong",
    )[0]
    if not hits:
        return []
    current = client.query(collection_name=COLLECTION, ids=[h["id"] for h in hits],
                           output_fields=fields, consistency_level="Strong")
    rows = {r["id"]: r for r in current}
    results = []
    for hit in hits:
        row = rows.get(hit["id"])
        if row and fingerprint(row) == hit["entity"]["fingerprint"]:
            results.append((row, float(hit["distance"])))
    return results


def sync(client):
    """只更新变更的切片。每批独立写入，中断后重新运行即可继续。"""
    fields = ["id", "course", "kind", "source", "text"]
    rows = {r["id"]: r for r in read_rows(client, COLLECTION, fields)}
    if not rows:
        raise ValueError("教材集合为空，未改动语义索引。")
    if not client.has_collection(INDEX):
        create_index(client)
    elif client.describe_collection(INDEX)["description"] != DESCRIPTION:
        raise ValueError(f"{INDEX} 已被其他用途占用，未改动该集合。")
    existing = {r["id"]: r["fingerprint"] for r in read_rows(client, INDEX, ["id", "fingerprint"])}
    changed = [row for key, row in rows.items() if existing.get(key) != fingerprint(row)]
    done = 0
    for batch in batched(changed, 16):
        vectors = embed([passage(r) for r in batch])
        data = [dict(id=r["id"], course=r["course"], kind=r["kind"],
                     fingerprint=fingerprint(r), embedding=v)
                for r, v in zip(batch, vectors, strict=True)]
        client.upsert(collection_name=INDEX, data=data, timeout=60)
        done += len(data)
        if done % 256 == 0 or done == len(changed):
            print(f"已更新 {done}/{len(changed)} 个向量", flush=True)
    removed = existing.keys() - rows.keys()
    if removed:
        client.delete(collection_name=INDEX, ids=sorted(removed))
    if changed or removed:
        client.flush(collection_name=INDEX, timeout=120)
    return {"total": len(rows), "updated": done, "removed": len(removed)}


if __name__ == "__main__":
    with closing(connect()) as client:
        print(INDEX, sync(client))
