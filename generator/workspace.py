"""在本项目工作目录内创建临时子目录，避免依赖系统临时目录权限。"""
from __future__ import annotations

import shutil
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4


@contextmanager
def temp_dir(base: Path, prefix: str = "tmp-"):
    parent = Path(base)
    parent.mkdir(parents=True, exist_ok=True)
    folder = parent / f"{prefix}{uuid4().hex[:12]}"
    folder.mkdir(parents=True, exist_ok=True)
    try:
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)
