"""PyMilvus 基础接入演示：连接、临时集合、写入、检索、清理。

测试向量全部内置且确定，不调用外部大模型 API，也不改动已有业务集合。
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    # 直接运行 examples/ 下的脚本时，把项目根目录加入导入路径。
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pymilvus import DataType, MilvusClient

from config import ConfigurationError, load_settings

COLLECTION_PREFIX = "teaching_agent_pymilvus_"
VECTOR_DIMENSION = 4
METRIC_TYPE = "COSINE"

# 四个坐标方向分别代表不同知识点，第三条向量是两个方向的线性组合。
DETERMINISTIC_RECORDS: tuple[dict[str, Any], ...] = (
    {"id": 1, "vector": [1.0, 0.0, 0.0, 0.0], "label": "面向对象"},
    {"id": 2, "vector": [0.0, 1.0, 0.0, 0.0], "label": "数据库事务"},
    {"id": 3, "vector": [0.8, 0.6, 0.0, 0.0], "label": "类与对象"},
    {"id": 4, "vector": [0.0, 0.0, 1.0, 0.0], "label": "计算机网络"},
    {"id": 5, "vector": [0.0, 0.0, 0.0, 1.0], "label": "操作系统"},
)

SEARCH_CASES: tuple[dict[str, Any], ...] = (
    {
        "name": "基向量 [1.0, 0.0, 0.0, 0.0]",
        "vector": [1.0, 0.0, 0.0, 0.0],
        "expected_top_id": 1,
    },
    {
        "name": "组合向量 [0.8, 0.6, 0.0, 0.0]",
        "vector": [0.8, 0.6, 0.0, 0.0],
        "expected_top_id": 3,
    },
)


def _make_client(uri: str, token: str | None) -> MilvusClient:
    return MilvusClient(uri=uri, token=token or "", timeout=10.0)


def run_demo(
    uri: str,
    *,
    token: str | None = None,
    verbose: bool = True,
) -> dict[str, Any]:
    """执行完整 PyMilvus 示例并返回结果摘要，临时集合在 finally 中清理。"""
    collection_name = f"{COLLECTION_PREFIX}{uuid.uuid4().hex[:12]}"
    client = _make_client(uri, token)
    creation_attempted = False
    cleanup_ok = False
    collections_after: list[str] = []
    result: dict[str, Any] = {}

    try:
        server_version = client.get_server_version()
        collections_before = list(client.list_collections())
        if collection_name in collections_before:
            raise RuntimeError("随机生成的临时集合名已存在，已中止以免误删数据。")

        schema = MilvusClient.create_schema(auto_id=False, enable_dynamic_field=False)
        schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True)
        schema.add_field(
            field_name="vector",
            datatype=DataType.FLOAT_VECTOR,
            dim=VECTOR_DIMENSION,
        )
        schema.add_field(
            field_name="label",
            datatype=DataType.VARCHAR,
            max_length=128,
        )

        index_params = client.prepare_index_params()
        index_params.add_index(
            field_name="vector",
            index_name="vector_cosine",
            index_type="AUTOINDEX",
            metric_type=METRIC_TYPE,
        )

        creation_attempted = True
        client.create_collection(
            collection_name=collection_name,
            schema=schema,
            index_params=index_params,
            consistency_level="Strong",
        )

        records = [dict(record) for record in DETERMINISTIC_RECORDS]
        insert_result = client.insert(collection_name=collection_name, data=records)
        inserted_count = int(
            insert_result.get("insert_count", len(insert_result.get("ids", [])))
        )
        if inserted_count != len(DETERMINISTIC_RECORDS):
            raise RuntimeError(
                f"写入数量异常：期望 {len(DETERMINISTIC_RECORDS)}，实际 {inserted_count}。"
            )

        raw_results = client.search(
            collection_name=collection_name,
            data=[list(case["vector"]) for case in SEARCH_CASES],
            limit=3,
            output_fields=["label"],
            search_params={"metric_type": METRIC_TYPE, "params": {}},
        )

        search_results: list[dict[str, Any]] = []
        for case, raw_hits in zip(SEARCH_CASES, raw_results, strict=True):
            hits = [
                {
                    "id": int(hit["id"]),
                    "score": float(hit["distance"]),
                    "label": str(hit.get("entity", {}).get("label", "")),
                }
                for hit in raw_hits
            ]
            if not hits:
                raise RuntimeError(f"查询没有返回结果：{case['name']}")
            if hits[0]["id"] != case["expected_top_id"]:
                raise RuntimeError(
                    f"检索结果不符合预期：{case['name']} 期望 top1 为 "
                    f"{case['expected_top_id']}，实际为 {hits[0]['id']}。"
                )
            if abs(hits[0]["score"] - 1.0) > 1e-4:
                raise RuntimeError(
                    f"top1 余弦相似度应接近 1.0，实际为 {hits[0]['score']:.6f}。"
                )
            scores = [hit["score"] for hit in hits]
            if scores != sorted(scores, reverse=True):
                raise RuntimeError("检索结果未按相似度从高到低排列。")

            search_results.append(
                {
                    "name": case["name"],
                    "expected_top_id": case["expected_top_id"],
                    "hits": hits,
                }
            )

        result = {
            "server_version": server_version,
            "collection_name": collection_name,
            "dimension": VECTOR_DIMENSION,
            "metric_type": METRIC_TYPE,
            "inserted_count": inserted_count,
            "search_results": search_results,
            "collections_before": collections_before,
        }
    finally:
        try:
            # 仅在本次调用确实尝试创建过唯一临时集合时才可能有清理动作。
            if creation_attempted:
                if client.has_collection(collection_name):
                    client.drop_collection(collection_name)
                cleanup_ok = not client.has_collection(collection_name)
            else:
                cleanup_ok = True
            collections_after = list(client.list_collections())
        finally:
            client.close()

    if creation_attempted and not cleanup_ok:
        raise RuntimeError(
            f"临时集合清理失败：{collection_name}。请人工检查，且不要删除其他集合。"
        )

    result["cleanup_ok"] = cleanup_ok
    result["collections_after"] = collections_after

    if verbose:
        print("=== PyMilvus 向量检索演示 ===")
        print(f"Milvus 版本：{result['server_version']}")
        print(f"操作前集合列表：{result['collections_before']}")
        print(
            f"临时集合：{result['collection_name']} "
            f"（向量维度={VECTOR_DIMENSION}，度量方式={METRIC_TYPE}）"
        )
        print(f"确定性测试向量写入数量：{result['inserted_count']}")
        for search in result["search_results"]:
            print(f"\n查询向量：{search['name']}（期望 top1 id={search['expected_top_id']}）")
            for rank, hit in enumerate(search["hits"], start=1):
                print(
                    f"  {rank}. id={hit['id']} | 标签={hit['label']} | "
                    f"余弦相似度={hit['score']:.6f}"
                )
        print("\n检索结果与预期一致：是")
        print(f"临时集合清理并复查通过：{str(cleanup_ok)}")
        print(f"连接已关闭；操作后集合列表：{collections_after}")

    return result


def main() -> int:
    try:
        settings = load_settings()
        run_demo(settings.milvus_uri, token=settings.milvus_token)
    except ConfigurationError as exc:
        print(f"[配置提示] {exc}")
        return 2
    except Exception as exc:
        print(f"[Milvus 演示失败] {type(exc).__name__}: {exc}")
        print("请确认本机 Milvus 已启动，且 .env 中 MILVUS_URI 配置正确。")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
