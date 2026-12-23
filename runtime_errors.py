"""命令行边界统一处理错误，不把 SDK 原始响应、密钥或教材内容写到终端。"""
import json
import sys
from zipfile import BadZipFile

from docx.opc.exceptions import PackageNotFoundError
from langchain_core.exceptions import OutputParserException
from openai import APIConnectionError, AuthenticationError, RateLimitError
from pydantic import ValidationError
from pypdf.errors import PdfReadError

from config import ConfigurationError


def hint(error):
    if isinstance(error, BaseExceptionGroup):
        return hint(error.exceptions[0])
    if isinstance(error, (ConfigurationError, UserError)):
        return str(error)
    if isinstance(error, AuthenticationError):
        return "模型鉴权失败，请核对 .env 的密钥及服务地址。"
    if isinstance(error, RateLimitError):
        return "模型服务限流，请检查额度并稍后再试。"
    if isinstance(error, (APIConnectionError, TimeoutError, ConnectionError)):
        return "连接超时或中断，请检查服务地址和网络后重试。"
    if isinstance(error, PermissionError):
        return "文件被占用或目录不可写，请关闭 Word 并检查权限。"
    if isinstance(error, FileNotFoundError):
        return "文件不存在，请核对输入路径。"
    if isinstance(error, (BadZipFile, PdfReadError, PackageNotFoundError, UnicodeError)):
        return "文档损坏或编码不符，请检查 PDF、DOCX 或 UTF-8 文本。"
    if isinstance(error, (ValidationError, OutputParserException, json.JSONDecodeError)):
        return "JSON 格式或字段无效，请检查输入或重新生成出错章节。"
    if type(error).__module__.startswith("pymilvus"):
        return "Milvus 操作失败，请检查 Docker、19530 端口和集合名。"
    if isinstance(error, ValueError):
        return "输入或输出不符合要求，请检查参数、文件内容和资料来源。"
    return f"操作失败（{type(error).__name__}），请检查服务状态和配置。"


class UserError(ValueError):
    """仅用于应用自己编写的可公开提示。"""


def run_cli(main):
    try:
        return main()
    except Exception as error:
        print(str(error) if isinstance(error, UserError) else hint(error), file=sys.stderr)
        raise SystemExit(1) from None
