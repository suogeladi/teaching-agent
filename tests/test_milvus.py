"""真实 Milvus 集成测试；仅使用唯一临时集合，并在结束后验证已清理。"""

from __future__ import annotations

import math

import pytest
from pymilvus import MilvusClient

from config import load_settings
from examples.langchain_milvus_demo import (
    COLLECTION_PREFIX as LANGCHAIN_PREFIX,
    EMBEDDING_DIMENSION,
    QUERY,
    DeterministicKeywordEmbeddings,
    create_sample_documents,
)
from examples.langchain_milvus_demo import run_demo as run_langchain_demo
from examples.milvus_demo import (
    COLLECTION_PREFIX as PYMILVUS_PREFIX,
    METRIC_TYPE,
    SEARCH_CASES,
    VECTOR_DIMENSION,
)
from examples.milvus_demo import run_demo as run_pymilvus_demo


def _milvus_settings():
    return load_settings()


def test_offline_embedding_is_deterministic_and_normalized() -> None:
    embeddings = DeterministicKeywordEmbeddings(EMBEDDING_DIMENSION)
    first = embeddings.embed_query("类和对象有什么区别？")
    second = embeddings.embed_query("类和对象有什么区别？")
    documents = embeddings.embed_documents(["类与对象", "变量与数据类型"])

    assert first == second
    assert len(first) == EMBEDDING_DIMENSION
    assert len(documents) == 2
    assert all(len(vector) == EMBEDDING_DIMENSION for vector in documents)
    assert math.isclose(sum(value * value for value in first), 1.0, rel_tol=1e-9)
    assert math.isclose(sum(value * value for value in documents[0]), 1.0, rel_tol=1e-9)
    assert first != documents[0]


def test_pymilvus_demo_full_lifecycle() -> None:
    settings = _milvus_settings()
    result = run_pymilvus_demo(
        settings.milvus_uri,
        token=settings.milvus_token,
        verbose=False,
    )

    assert result["server_version"]
    assert result["dimension"] == VECTOR_DIMENSION
    assert result["metric_type"] == METRIC_TYPE
    assert result["inserted_count"] == 5
    assert len(result["search_results"]) == len(SEARCH_CASES)
    for case, observed in zip(SEARCH_CASES, result["search_results"], strict=True):
        hits = observed["hits"]
        assert hits[0]["id"] == case["expected_top_id"]
        assert hits[0]["score"] == pytest.approx(1.0, abs=1e-4)
        assert [hit["score"] for hit in hits] == sorted(
            (hit["score"] for hit in hits), reverse=True
        )
    assert result["cleanup_ok"] is True
    assert result["collection_name"] not in result["collections_after"]
    assert set(result["collections_after"]) == set(result["collections_before"])


def test_langchain_milvus_demo_full_lifecycle() -> None:
    settings = _milvus_settings()
    result = run_langchain_demo(
        settings.milvus_uri,
        token=settings.milvus_token,
        verbose=False,
    )

    assert result["document_count"] == len(create_sample_documents()) >= 5
    assert result["document_count"] == len(result["inserted_ids"])
    assert result["query"] == QUERY
    assert result["scored_results"][0]["doc_id"] == "python-oop"
    assert all("doc_id" in item["metadata"] for item in result["scored_results"])
    scores = [item["score"] for item in result["scored_results"]]
    assert scores == sorted(scores, reverse=True)
    assert result["search_results"]
    assert len(result["retriever_results"]) == 3
    assert result["retriever_results"][0]["doc_id"] == "python-oop"
    assert result["cleanup_ok"] is True


def test_no_temporary_collections_remain_after_demo_runs() -> None:
    settings = _milvus_settings()
    client = MilvusClient(
        uri=settings.milvus_uri,
        token=settings.milvus_token or "",
        timeout=10,
    )
    try:
        names = list(client.list_collections())
    finally:
        client.close()

    leftovers = [
        name
        for name in names
        if name.startswith(PYMILVUS_PREFIX) or name.startswith(LANGCHAIN_PREFIX)
    ]
    assert leftovers == []
