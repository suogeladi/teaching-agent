"""LangChain + Milvus 基础集成演示。

默认使用确定性的离线关键词向量，只验证 Document 入库、带分数检索和
Retriever 流程，不代表真实语义检索效果。传入 --real-embeddings 且配置
OPENAI_API_KEY、OPENAI_EMBEDDING_MODEL 后，才会调用真实 Embedding 服务。
"""

from __future__ import annotations

import argparse
import hashlib
import math
import re
import sys
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    # 直接运行 examples/ 下的脚本时，把项目根目录加入导入路径。
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_milvus import Milvus
from pymilvus import MilvusClient

from config import ConfigurationError, load_settings
from llm import create_openai_embeddings

COLLECTION_PREFIX = "teaching_agent_langchain_"
EMBEDDING_DIMENSION = 32
QUERY = "类和对象有什么区别？"

INDEX_PARAMS: dict[str, Any] = {
    "index_type": "AUTOINDEX",
    "metric_type": "COSINE",
    "params": {},
}
SEARCH_PARAMS: dict[str, Any] = {"metric_type": "COSINE", "params": {}}

# 每个元组对应向量的一个语义维度，仅覆盖本教学示例中的基础词汇。
FEATURE_GROUPS: tuple[tuple[str, ...], ...] = (
    ("类", "对象", "实例", "继承", "封装", "多态", "属性", "方法", "class", "object"),
    ("变量", "数据类型", "整数", "浮点数", "字符串", "布尔", "type("),
    ("流程控制", "条件", "分支", "循环", "遍历", "for", "while", "if"),
    ("函数", "def", "参数", "返回值", "调用"),
    ("异常", "错误", "try", "except", "捕获", "报错"),
    ("列表", "字典", "元组", "键值对", "索引"),
    ("Milvus", "向量", "Embedding", "相似度", "检索"),
)


def create_sample_documents() -> list[Document]:
    """构造 6 条中文 Python 教学文档，元数据用于在检索结果中展示来源。"""
    rows = [
        (
            "python-oop",
            "面向对象",
            "Python 面向对象基础：类（class）是创建对象的模板，对象是类的实例。"
            "类中定义属性和方法；继承、封装和多态是面向对象的三大特性。",
        ),
        (
            "python-variables",
            "变量与数据",
            "变量用于保存数据。常见的数据包括整数、浮点数、字符串和布尔值，"
            "可以用 type() 查看一个值的具体种类。",
        ),
        (
            "python-control",
            "流程控制",
            "if 语句根据条件选择分支，for 循环适合遍历序列，"
            "while 循环在条件成立时重复执行循环体。",
        ),
        (
            "python-functions",
            "函数",
            "使用 def 定义函数，函数可以接收参数并返回结果；"
            "调用函数时应传递正确数量和顺序的参数。",
        ),
        (
            "python-exceptions",
            "异常处理",
            "程序运行时可能发生错误，可以使用 try/except 捕获异常并给出提示，"
            "避免程序因为一个错误而直接崩溃。",
        ),
        (
            "python-collections",
            "列表与字典",
            "列表用方括号保存有序元素，字典用键值对保存数据，"
            "可以通过键快速查找对应的值，也可以按索引访问列表元素。",
        ),
    ]
    return [
        Document(
            page_content=content,
            metadata={
                "doc_id": doc_id,
                "course": "Python 程序设计",
                "topic": topic,
                "source": "教学示例",
            },
        )
        for doc_id, topic, content in rows
    ]


class DeterministicKeywordEmbeddings(Embeddings):
    """离线模拟 Embedding：关键词计数 + 字符 n-gram 哈希，仅用于流程验证。"""

    def __init__(self, dimension: int = EMBEDDING_DIMENSION) -> None:
        if dimension <= len(FEATURE_GROUPS):
            raise ValueError("dimension 必须大于关键词特征组的数量。")
        self.dimension = dimension

    @staticmethod
    def _count_term(text: str, term: str) -> int:
        term = term.lower()
        if term.isascii() and term.isalpha():
            pattern = rf"(?<![a-z0-9_]){re.escape(term)}(?![a-z0-9_])"
            return len(re.findall(pattern, text))
        return text.count(term)

    def _embed_one(self, text: str) -> list[float]:
        if not isinstance(text, str):
            raise TypeError("Embedding 输入必须是字符串。")
        lowered = text.lower()
        vector = [0.0] * self.dimension

        # 可解释的语义维度：每个特征组占一维，统计相应关键词出现次数。
        for index, terms in enumerate(FEATURE_GROUPS):
            vector[index] = float(
                sum(self._count_term(lowered, term) for term in terms)
            )

        # 未登录词使用稳定的字符二元组哈希补充，保证任意非空文本都有非零向量。
        compact = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", lowered)
        tokens = [compact[i : i + 2] for i in range(len(compact) - 1)]
        tokens.extend(re.findall(r"[a-z0-9_]+", lowered))
        bucket_count = self.dimension - len(FEATURE_GROUPS)
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            bucket = len(FEATURE_GROUPS) + (
                int.from_bytes(digest[:4], "big") % bucket_count
            )
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[bucket] += sign

        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0.0:
            # 极端输入（例如只有一个 ASCII 字符）没有二元组时，用稳定哈希兜底。
            digest = hashlib.sha256(text.encode("utf-8")).digest()
            bucket = len(FEATURE_GROUPS) + (
                int.from_bytes(digest[:4], "big") % bucket_count
            )
            vector[bucket] = 1.0
            norm = 1.0
        return [round(value / norm, 12) for value in vector]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed_one(text)


def _connection_args(uri: str, token: str | None) -> dict[str, Any]:
    args: dict[str, Any] = {"uri": uri}
    if token:
        args["token"] = token
    return args


def run_demo(
    uri: str,
    embeddings: Embeddings | None = None,
    *,
    token: str | None = None,
    verbose: bool = True,
    mode_label: str = "离线模拟向量（仅验证集成流程，不代表真实语义效果）",
) -> dict[str, Any]:
    """写入文档、执行三种检索并清理临时集合，返回真实检索摘要。"""
    embedding = (
        embeddings
        if embeddings is not None
        else DeterministicKeywordEmbeddings(EMBEDDING_DIMENSION)
    )
    collection_name = f"{COLLECTION_PREFIX}{uuid.uuid4().hex[:12]}"
    documents = create_sample_documents()
    doc_ids = [str(document.metadata["doc_id"]) for document in documents]
    connection_args = _connection_args(uri, token)

    # 先确认唯一名称当前不存在；这样 finally 中可以安全地只清理该名称。
    probe_client = MilvusClient(**connection_args, timeout=10.0)
    try:
        if probe_client.has_collection(collection_name):
            raise RuntimeError("随机生成的临时集合名已存在，已中止以免误删数据。")
    finally:
        probe_client.close()

    vector_store: Milvus | None = None
    cleanup_ok = False
    result: dict[str, Any] = {}
    try:
        # langchain-milvus 0.4.0 在首次自建集合时，如果给 Milvus 传入 timeout，
        # 会把 timeout 同时放进 insert 的 kwargs，造成重复参数错误；这里不设置。
        vector_store = Milvus(
            embedding_function=embedding,
            collection_name=collection_name,
            connection_args=connection_args,
            index_params=INDEX_PARAMS,
            search_params=SEARCH_PARAMS,
            auto_id=False,
            enable_dynamic_field=True,
            drop_old=False,
            primary_field="pk",
            text_field="text",
            vector_field="vector",
        )

        inserted_ids = vector_store.add_documents(documents, ids=doc_ids)
        if [str(item) for item in inserted_ids] != doc_ids:
            raise RuntimeError(
                f"写入主键与预期不一致：期望 {doc_ids}，实际 {inserted_ids}。"
            )

        scored_pairs = vector_store.similarity_search_with_score(QUERY, k=3)
        scored_results = [
            {
                "doc_id": document.metadata.get("doc_id"),
                "page_content": document.page_content,
                "metadata": dict(document.metadata),
                "score": float(score),
            }
            for document, score in scored_pairs
        ]
        if not scored_results:
            raise RuntimeError("带分数检索没有返回文档。")
        if scored_results[0]["doc_id"] != "python-oop":
            raise RuntimeError(
                "相似度最高的文档应为 python-oop，实际为 "
                f"{scored_results[0]['doc_id']}；请检查向量或检索配置。"
            )
        scores = [item["score"] for item in scored_results]
        if any(
            scores[index] < scores[index + 1] - 1e-6
            for index in range(len(scores) - 1)
        ):
            raise RuntimeError("带分数检索的结果未按相似度从高到低排列。")

        plain_results = vector_store.similarity_search(QUERY, k=3)
        retriever = vector_store.as_retriever(search_kwargs={"k": 3})
        retriever_results = retriever.invoke(QUERY)
        if not plain_results or not retriever_results:
            raise RuntimeError("similarity_search 或 Retriever 没有返回文档。")

        result = {
            "collection_name": collection_name,
            "mode_label": mode_label,
            "document_count": len(documents),
            "inserted_ids": [str(item) for item in inserted_ids],
            "query": QUERY,
            "scored_results": scored_results,
            "search_results": [
                {
                    "doc_id": document.metadata.get("doc_id"),
                    "metadata": dict(document.metadata),
                }
                for document in plain_results
            ],
            "retriever_results": [
                {
                    "doc_id": document.metadata.get("doc_id"),
                    "metadata": dict(document.metadata),
                }
                for document in retriever_results
            ],
        }
    finally:
        cleanup_client = MilvusClient(**connection_args, timeout=10.0)
        try:
            if cleanup_client.has_collection(collection_name):
                cleanup_client.drop_collection(collection_name)
            cleanup_ok = not cleanup_client.has_collection(collection_name)
        finally:
            cleanup_client.close()
        if vector_store is not None:
            try:
                vector_store.client.close()
            except Exception:
                pass

    if not cleanup_ok:
        raise RuntimeError(
            f"临时集合清理失败：{collection_name}。请人工检查，且不要删除其他集合。"
        )

    result["cleanup_ok"] = cleanup_ok
    if verbose:
        print("=== LangChain × Milvus 基础集成演示 ===")
        print(f"向量模式：{mode_label}")
        print(f"临时集合：{collection_name}")
        print(f"LangChain Document 写入数量：{len(documents)}")
        print(f"查询：{QUERY}")
        print("similarity_search_with_score（COSINE，越大越相关）：")
        for rank, item in enumerate(result["scored_results"], start=1):
            print(
                f"  {rank}. {item['doc_id']} | score={item['score']:.4f} | "
                f"metadata={item['metadata']}"
            )
        print(
            "similarity_search 返回 doc_id：",
            [item["doc_id"] for item in result["search_results"]],
        )
        print(
            "Retriever 返回 doc_id：",
            [item["doc_id"] for item in result["retriever_results"]],
        )
        print(f"临时集合清理并复查通过：{str(cleanup_ok)}")
        print("说明：离线模拟向量只验证集成流程，不等同于真实 Embedding 的语义效果。")

    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LangChain 与 Milvus 基础集成演示")
    parser.add_argument(
        "--real-embeddings",
        action="store_true",
        help="调用 .env 中配置的真实 Embedding 模型（会产生网络请求和调用费用）",
    )
    args = parser.parse_args(argv)

    try:
        settings = load_settings()
        if args.real_embeddings:
            embeddings: Embeddings = create_openai_embeddings(settings)
            mode_label = f"真实 Embedding 模型：{settings.openai_embedding_model}"
        else:
            embeddings = DeterministicKeywordEmbeddings(EMBEDDING_DIMENSION)
            mode_label = (
                "离线模拟向量（关键词计数 + 字符二元组哈希；"
                "仅验证集成流程，不代表真实语义效果）"
            )
        run_demo(
            settings.milvus_uri,
            embeddings,
            token=settings.milvus_token,
            mode_label=mode_label,
        )
    except ConfigurationError as exc:
        print(f"[配置提示] {exc}")
        return 2
    except Exception as exc:
        print(f"[LangChain × Milvus 演示失败] {type(exc).__name__}: {exc}")
        print("请确认 Milvus 已启动，并检查 .env 与向量模型配置。")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
