"""本地文件切片与 Milvus 检索。仅 --index 会发送文本到嵌入服务。"""

import argparse
from runtime_errors import UserError
from hashlib import sha256
from pathlib import Path

from docx import Document as Word
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pymilvus import MilvusClient
from pypdf import PdfReader

from config import load_settings
from llm import create_openai_embeddings

SAMPLES = Path(__file__).resolve().parents[1] / "data" / "day3"


def load_file(path: Path) -> list[Document]:
    if not path.is_file():
        raise FileNotFoundError(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        pages = [page.extract_text() or "" for page in PdfReader(path).pages]
    elif suffix == ".docx":
        word = Word(path)
        lines = [p.text for p in word.paragraphs]
        for table in word.tables:
            lines.extend(" | ".join(c.text for c in row.cells) for row in table.rows)
        pages = ["\n".join(lines)]
    elif suffix in {".txt", ".md"}:
        pages = [path.read_text(encoding="utf-8-sig")]
    else:
        raise UserError(f"不支持的文件格式：{suffix}")
    docs = [
        Document(page_content=text.strip(), metadata={"source": path.name, "page": n})
        for n, text in enumerate(pages, 1) if text.strip()
    ]
    if not docs:
        raise UserError(f"{path.name} 无可提取文本，扫描件请先做 OCR。")
    return docs


def split(docs, size=200, overlap=40):
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=size, chunk_overlap=overlap, add_start_index=True,
        separators=["\n\n", "\n", "。", "！", "？", "，", " ", ""],
        keep_separator="end",
    )
    return splitter.split_documents(docs)


def index_and_search(chunks, query):
    settings = load_settings()
    client = MilvusClient(uri=settings.milvus_uri, token=settings.milvus_token or "", timeout=10)
    try:
        model = create_openai_embeddings(settings)
        texts = [chunk.page_content for chunk in chunks]
        vectors = model.embed_documents(texts + [query], chunk_size=16)
        query_vector = vectors.pop()
        # 按模型与切片内容划分集合，重复运行同一批次使用相同主键。
        batch = sha256((model.model + repr([(c.metadata, c.page_content)
                                           for c in chunks])).encode()).hexdigest()[:16]
        name = "teaching_day3_" + batch
        if not client.has_collection(name):
            client.create_collection(name, dimension=len(query_vector), metric_type="COSINE",
                                     auto_id=False, enable_dynamic_field=True)
        rows = [
            dict(id=i, vector=v, text=c.page_content, **c.metadata)
            for i, (c, v) in enumerate(zip(chunks, vectors, strict=True))
        ]
        client.upsert(collection_name=name, data=rows)
        count = client.query(collection_name=name, filter="", output_fields=["count(*)"],
                             consistency_level="Strong")[0]["count(*)"]
        print(f"集合 {name} | 维度 {len(query_vector)} | 实际记录 {count}")
        if count != len(rows):
            raise RuntimeError("入库数量不符")
        hits = client.search(collection_name=name, data=[query_vector], limit=2,
                             output_fields=["source", "page", "start_index", "text"],
                             consistency_level="Strong")[0]
        print("问题", query)
        for hit in hits:
            doc = hit["entity"]
            print(f"{hit['distance']:.4f} {doc['source']} 第{doc['page']}页 "
                  f"偏移{doc['start_index']} {doc['text']}")
    finally:
        client.close()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("files", nargs="*", type=Path)
    cli.add_argument("--index", action="store_true")
    cli.add_argument("--query", default="怎么在列表末尾追加一个新元素？")
    args = cli.parse_args()
    paths = args.files or [SAMPLES / "python.md", SAMPLES / "database.txt"]
    docs = [doc for path in paths for doc in load_file(path)]
    chunks = split(docs)
    print(f"{len(paths)} 个文件 | 100/15 切片 {len(split(docs, 100, 15))} | 200/40 切片 {len(chunks)}")
    if args.index:
        index_and_search(chunks, args.query)
    else:
        for chunk in chunks:
            print(chunk.metadata, chunk.page_content[:40])


if __name__ == "__main__":
    from runtime_errors import run_cli
    run_cli(main)
