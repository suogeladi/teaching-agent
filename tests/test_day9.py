import json
from zipfile import BadZipFile

import httpx
import pytest
from openai import AuthenticationError, RateLimitError
from pymilvus.exceptions import MilvusException

from examples.day3 import load_file
from examples.day4 import FALLBACK, answer, select
from generator.pipeline import evidence
from generator.word import export
from runtime_errors import UserError, hint


@pytest.mark.parametrize("error, expected", [
    (FileNotFoundError(), "文件不存在"),
    (BadZipFile(), "文档损坏"),
    (TimeoutError(), "超时"),
    (MilvusException(message="internal"), "Milvus"),
    (json.JSONDecodeError("error", "", 0), "JSON"),
    (PermissionError(), "关闭 Word"),
])
def test_hints(error, expected):
    assert expected in hint(error)


@pytest.mark.parametrize("kind, code, expected", [
    (AuthenticationError, 401, "鉴权"), (RateLimitError, 429, "限流"),
])
def test_api_hint(kind, code, expected):
    response = httpx.Response(code, request=httpx.Request("POST", "https://example.org"))
    message = hint(kind("secret-value", response=response, body=None))
    assert expected in message and "secret-value" not in message


def test_empty_file(tmp_path):
    path = tmp_path / "empty.txt"
    path.touch()
    with pytest.raises(UserError, match="无可提取文本"):
        load_file(path)


def test_unsupported(tmp_path):
    path = tmp_path / "a.bin"
    path.touch()
    with pytest.raises(UserError, match="不支持"):
        load_file(path)


def test_unavailable():
    assert answer(None, "未知", []) == FALLBACK
    assert not select("列表的 reverse() 做什么", [
        {"distance": 0.8, "entity": {"source": "python.md", "text": "列表 append"}}])


def test_conflict():
    site = dict(url="https://example.org", title="示例", text="甲")
    with pytest.raises(UserError, match="冲突"):
        evidence([], [dict(site, conflict=True)])
    with pytest.raises(UserError, match="不同摘要"):
        evidence([], [site, dict(site, text="乙")])


def test_export_failure(tmp_path, monkeypatch):
    from docx.document import Document
    dest = tmp_path / "test.docx"
    dest.write_bytes(b"original")
    def fail(*args):
        raise PermissionError()
    monkeypatch.setattr(Document, "save", fail)
    with pytest.raises(PermissionError):
        export("new", dest)
    assert dest.read_bytes() == b"original"
