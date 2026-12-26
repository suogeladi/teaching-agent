"""Import the bundled course snapshot once. Never replace a managed collection."""
import json
import re
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from pymilvus import DataType, Function, FunctionType, MilvusClient
from config import load_settings

ROOT = Path(__file__).resolve().parent / "data" / "courses"
COLLECTION = "builtin_courses"
GROUPS = {
    COLLECTION: "计算机课程 · 全部",
    "builtin_plans": "课堂教案",
    "builtin_discrete": "离散数学",
    "builtin_cprog": "C 语言程序设计",
    "builtin_ds": "数据结构",
    "builtin_oop": "面向对象程序设计",
    "builtin_logic": "数字逻辑",
    "builtin_arch": "计算机组成原理",
    "builtin_os": "操作系统",
    "builtin_db": "数据库原理与应用",
    "builtin_net": "计算机网络",
    "builtin_embedded": "嵌入式系统",
    "builtin_linux": "Linux 系统内核分析",
    "builtin_compiler": "编译原理",
    "builtin_algo": "算法设计与分析",
    "builtin_se": "软件工程",
    "builtin_rcore": "操作系统实践 · rCore",
    "builtin_web": "Web 开发",
    "builtin_data": "数据科学",
    "builtin_ai": "人工智能",
    "builtin_ml": "机器学习",
    "builtin_rust": "Rust 程序设计",
}
DESCRIPTION = "内置教材知识库。每行存储一个教材切片，同一篇资料用 file 关联，按 page 和 start_index 排序阅读。"
FIELD_COMMENTS = {
    "id": "切片编号。每个切片的唯一主键，同一篇教材可包含多个切片。",
    "course": "课程分类名称。例如数据结构、操作系统、计算机网络。",
    "source": "资料短标题。课程名称和资料类型分别存放在 course 和 kind，同名资料用 file 区分。",
    "file": "文档标识。采用原始文件的相对路径，同一篇资料的所有切片共用此值。",
    "url": "原文链接。没有外部链接时为空。",
    "kind": "资料类型。内置资料分为教材、讲义、教案、练习、实验、参考答案。",
    "page": "原文页码，从 1 开始。没有分页的文本统一记为第 1 页。",
    "start_index": "切片首字符在整理后全文中的位置，从 0 开始计数，用于排序和定位原文。",
    "text": "教材切片正文。用于全文检索，并为问答和教学创作提供参考内容。",
    "bm25": "全文检索稀疏向量。Milvus 根据 text 中文分词结果自动生成和更新，无需手动填写。",
}


def connect():
    settings = load_settings()
    return MilvusClient(uri=settings.milvus_uri, token=settings.milvus_token or "", timeout=10)


def create(client, name):
    schema = client.create_schema(auto_id=False, enable_dynamic_field=False, description=DESCRIPTION)

    def add(field, dtype, **options):
        schema.add_field(field, dtype, description=FIELD_COMMENTS[field], **options)

    add("id", DataType.INT64, is_primary=True)
    for field in ("course", "source", "file", "url", "kind"):
        add(field, DataType.VARCHAR, max_length=1024)
    add("page", DataType.INT64)
    add("start_index", DataType.INT64)
    add("text", DataType.VARCHAR, max_length=8192, enable_analyzer=True,
        analyzer_params={"type": "chinese"})
    add("bm25", DataType.SPARSE_FLOAT_VECTOR)
    schema.add_function(Function(name="course_text", function_type=FunctionType.BM25,
                                 input_field_names=["text"], output_field_names=["bm25"]))
    indexes = client.prepare_index_params()
    indexes.add_index(field_name="bm25", index_type="SPARSE_INVERTED_INDEX", metric_type="BM25")
    client.create_collection(collection_name=name, schema=schema, index_params=indexes, timeout=60)


def reading_text(doc):
    text = (ROOT / doc["file"]).read_text("utf8")
    if doc["base"] == "builtin_rcore":
        # Keep the upstream RST intact. Never run its Sphinx directives.
        text = re.sub(r"(?m)^\.\.(?: (?!\[|[\w-]+::)[^\n]*)?$(?:\n(?:[ \t]+[^\n]*|(?=\n)))*", "", text)
        text = re.sub(r"(?m)^\.\. (?:image|figure|code-block|code|literalinclude|highlight|toctree|list-table|math)::[^\n]*(?:\n +:[^\n]*)*", "", text)
        text = re.sub(r"(?m)^\.\. (?:note|hint|warning|important)::", "提示　", text)
        text = re.sub(r":(?:ref|doc|math|code):`([^`]+)`", r"\1", text)
        text = re.sub(r"(?m)^([^\n]+)\n([=-])\2{3,} *$", r"## \1", text)
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text


def split_document(doc):
    text = reading_text(doc)
    start = 0
    while start < len(text):
        end = min(start + 740, len(text))
        if end < len(text):
            cut = max(text.rfind(c, start+360, end) for c in ("\n", "。", "！", "？"))
            if cut >= 0:
                end = cut + 1
        part = text[start:end]
        if part.strip():
            yield {"start_index": start, "text": part}
        start = end


def normalize_title(course, source, kind):
    """Extract only known catalog prefixes, preserving the topic and existing type."""
    parts = source.split(" · ", 2)
    if len(parts) == 3:
        first, second, title = parts
        if first in ("讲义", "教案") and second == course:
            return title, kind or first
        if first == course and second in ("教材", "练习", "实验"):
            if second == "练习":
                title = re.sub(r"^(?:作业|Assignment)[:：]\s*", "", title)
            return title, kind or second
        if first == "rCore" and course == GROUPS["builtin_rcore"]:
            chapter = re.sub(r"^\d+\s+", "", second)
            if title in ("练习", "练习参考答案"):
                return chapter, kind or ("练习" if title == "练习" else "参考答案")
            if title == "引言":
                title = chapter + "引言"
            return title, kind or "教材"
    if course == GROUPS["builtin_plans"]:
        return source.removeprefix("教案 · "), kind or "教案"
    if not kind:
        raise ValueError(f"无法确定资料类型：{source}")
    return source, kind


def snapshot():
    docs = json.loads((ROOT / "catalog.json").read_text("utf8"))
    rows = []
    for doc in docs:
        parts = list(split_document(doc))
        if not parts:
            raise ValueError(doc["file"])
        course = GROUPS[doc["base"]]
        title, kind = normalize_title(course, doc["source"], doc.get("kind"))
        for part in parts:
            rows.append(dict(id=len(rows), file=doc["file"], kind=kind,
                             url=doc.get("url") or "", source=title, course=course,
                             page=1, start_index=part["start_index"], text=part["text"]))
    return rows


def migrate(client, target=COLLECTION):
    if client.has_collection(target):
        print(f"{target} already exists. No changes.")
        return
    rows = snapshot()
    stage = "course_import_" + uuid4().hex
    create(client, stage)
    print("Staging:", stage, flush=True)
    for offset in range(0, len(rows), 256):
        client.insert(collection_name=stage, data=rows[offset:offset+256], timeout=60)
    client.flush(collection_name=stage, timeout=120)
    actual = client.query(collection_name=stage, filter="", output_fields=list(rows[0]),
                          limit=len(rows)+1, consistency_level="Strong", timeout=60)
    if sorted(actual, key=lambda r: r["id"]) != rows:
        raise RuntimeError(f"Verification failed: {stage}")
    client.release_collection(collection_name=stage, timeout=60)
    client.rename_collection(old_name=stage, new_name=target)
    client.load_collection(collection_name=target, timeout=60)
    print(f"{target}: {len(set(r['file'] for r in rows))} documents, {len(rows)} chunks verified")


if __name__ == "__main__":
    with closing(connect()) as client:
        migrate(client)
