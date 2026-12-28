"""按会话和课程持久化生成/上传文件，使用访问 ID 与受控存储路径防止越界和覆盖。"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from generator.text_extract import IMAGE_TYPES, checked_text, extract_text
from generator.validation import validate_file
from generator.workspace import temp_dir
from runtime_errors import UserError

ALLOWED_EXTENSIONS: dict[str, str] = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
    "md": "text/markdown; charset=utf-8",
    "txt": "text/plain; charset=utf-8",
    "csv": "text/csv; charset=utf-8",
}
UPLOAD_EXTENSIONS = set(ALLOWED_EXTENSIONS)
MAX_UPLOAD_SIZE = 20 * 1024 * 1024
MAX_OUTPUT_SIZE = 80 * 1024 * 1024
RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def sanitize_display_name(name: str, ext: str) -> str:
    raw = re.split(r"[\\/]", str(name or ""))[-1]
    raw = re.sub(r"[\x00-\x1f\x7f]", "", raw).strip().strip(".")
    raw = re.sub(r'[<>:"|?*]', "_", raw)
    suffix = "." + ext.lower().lstrip(".")
    if raw.lower().endswith(suffix):
        base = raw[:-len(suffix)]
    else:
        base = raw
    base = base.strip().rstrip(". ")
    if not base:
        base = "未命名文件"
    if base.upper() in RESERVED_NAMES:
        base = "_" + base
    return (base[:100] + suffix)


class ArtifactStore:
    def __init__(self, store_dir: Path):
        self.store = Path(store_dir)
        self.store.mkdir(parents=True, exist_ok=True)
        self.db_path = self.store / "local.db"
        self.root = self.store / "files"
        self.root.mkdir(parents=True, exist_ok=True)
        self.work = self.store / "work"
        self.work.mkdir(parents=True, exist_ok=True)
        self._init()

    @contextmanager
    def _database(self):
        with closing(sqlite3.connect(self.db_path)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    def _init(self):
        with self._database() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS files(
                    id TEXT PRIMARY KEY,
                    chat TEXT NOT NULL DEFAULT '',
                    space TEXT NOT NULL DEFAULT '',
                    name TEXT NOT NULL,
                    ext TEXT NOT NULL,
                    mime TEXT NOT NULL,
                    size INTEGER NOT NULL,
                    created INTEGER NOT NULL,
                    stored TEXT NOT NULL,
                    text TEXT NOT NULL DEFAULT '',
                    meta TEXT NOT NULL DEFAULT '{}',
                    role TEXT NOT NULL DEFAULT 'output'
                )"""
            )
            db.execute("CREATE INDEX IF NOT EXISTS idx_files_chat ON files(chat)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_files_space ON files(space)")

    def _row(self, row) -> dict:
        data = dict(row)
        try:
            data["meta"] = json.loads(data.get("meta") or "{}")
        except ValueError:
            data["meta"] = {}
        return data

    @staticmethod
    def public(row: dict, *, include_text: bool = False) -> dict:
        info = {
            "id": row["id"],
            "name": row["name"],
            "ext": row["ext"],
            "kind": row["ext"],
            "mime": row["mime"],
            "size": row["size"],
            "created": row["created"],
            "role": row["role"],
            "chat": row.get("chat", ""),
            "space": row.get("space", ""),
            "meta": row.get("meta", {}),
        }
        if include_text:
            info["text"] = row.get("text", "")
        return info

    def get(self, file_id: str) -> dict | None:
        if not isinstance(file_id, str) or not re.fullmatch(r"[0-9a-f]{32}", file_id or ""):
            return None
        with self._database() as db:
            row = db.execute("SELECT * FROM files WHERE id=?", (file_id,)).fetchone()
        return self._row(row) if row else None

    def require(self, file_id: str) -> dict:
        row = self.get(file_id)
        if row is None:
            raise UserError("文件不存在或访问 ID 无效。")
        return row

    def public_by_id(self, file_id: str) -> dict:
        return self.public(self.require(file_id))

    def path_for(self, row_or_id: dict | str) -> Path:
        row = self.require(row_or_id) if isinstance(row_or_id, str) else row_or_id
        stored = str(row.get("stored") or "")
        if not stored or Path(stored).is_absolute() or ".." in Path(stored).parts or "/" in stored or "\\" in stored:
            raise UserError("文件存储路径无效。")
        root = self.root.resolve()
        path = (self.root / stored).resolve()
        try:
            path.relative_to(root)
        except ValueError as exc:
            raise UserError("文件存储路径越界，已拒绝访问。") from exc
        if not path.is_file():
            raise UserError("文件不存在或已失效。")
        return path

    def save_bytes(self, data: bytes, name: str, ext: str, *, chat: str = "", space: str = "",
                   role: str = "output", text: str = "", meta: dict | None = None) -> dict:
        ext = ext.lower().lstrip(".")
        if ext not in ALLOWED_EXTENSIONS:
            raise UserError(f"不支持的文件类型：{ext or '未知'}。")
        if not isinstance(data, (bytes, bytearray)) or len(data) == 0:
            raise UserError("文件内容为空，已停止保存。")
        limit = MAX_UPLOAD_SIZE if role == "upload" else MAX_OUTPUT_SIZE
        if len(data) > limit:
            raise UserError("文件超过大小限制，已停止保存。")
        display = sanitize_display_name(name, ext)
        self.root.mkdir(parents=True, exist_ok=True)
        file_id = uuid4().hex
        stored = f"{file_id}.{ext}"
        destination = self.root / stored
        while destination.exists():
            file_id = uuid4().hex
            stored = f"{file_id}.{ext}"
            destination = self.root / stored
        handle = NamedTemporaryFile(prefix=".part-", dir=self.root, delete=False)
        staging = Path(handle.name)
        try:
            with handle:
                handle.write(bytes(data))
            os.replace(staging, destination)
            os.chmod(destination, 0o600)
        except Exception:
            staging.unlink(missing_ok=True)
            raise
        created = int(time.time() * 1000)
        text_value = text or ""
        meta_value = json.dumps(meta or {}, ensure_ascii=False)
        with self._database() as db:
            db.execute(
                """INSERT INTO files(id,chat,space,name,ext,mime,size,created,stored,text,meta,role)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (file_id, chat or "", space or "", display, ext, ALLOWED_EXTENSIONS[ext],
                 len(data), created, stored, text_value, meta_value, role),
            )
        return self.public(self.require(file_id))

    def list_files(self, *, chat: str | None = None, space: str | None = None,
                   role: str | None = None, limit: int = 200) -> list[dict]:
        query = "SELECT id,chat,space,name,ext,mime,size,created,meta,role FROM files WHERE 1=1"
        params: list = []
        if chat is not None:
            query += " AND chat=?"
            params.append(chat)
        if space is not None:
            query += " AND space=?"
            params.append(space)
        if role is not None:
            query += " AND role=?"
            params.append(role)
        query += " ORDER BY created DESC LIMIT ?"
        params.append(max(1, min(500, limit)))
        with self._database() as db:
            rows = db.execute(query, params).fetchall()
        return [self.public(self._row(row)) for row in rows]

    def bind_chat(self, file_ids: list[str], chat: str, space: str = "") -> None:
        ids = [fid for fid in file_ids if isinstance(fid, str) and re.fullmatch(r"[0-9a-f]{32}", fid)]
        if not ids or not chat:
            return
        placeholders = ",".join("?" for _ in ids)
        with self._database() as db:
            db.execute(
                f"UPDATE files SET chat=?, space=CASE WHEN ?<>'' THEN ? ELSE space END "
                f"WHERE id IN ({placeholders})",
                [chat, space or "", space or "", *ids],
            )

    def accessible(self, file_id: str, *, chat: str = "", space: str = "",
                   allowed: set[str] | None = None) -> dict:
        row = self.require(file_id)
        if allowed and file_id in allowed:
            return row
        if chat and row.get("chat") == chat:
            return row
        if row.get("chat") == "" and row.get("space", "") == (space or ""):
            return row
        if space and row.get("space") == space:
            return row
        if chat == "" and row.get("chat") == "" and space == "" and row.get("space", "") == "":
            return row
        raise UserError("无权访问其他会话或课程的文件。")

    def delete(self, file_ids: list[str]) -> int:
        ids = [fid for fid in file_ids if isinstance(fid, str) and re.fullmatch(r"[0-9a-f]{32}", fid)]
        if not ids:
            return 0
        deleted = 0
        with self._database() as db:
            placeholders = ",".join("?" for _ in ids)
            rows = db.execute(f"SELECT * FROM files WHERE id IN ({placeholders})", ids).fetchall()
            for row in rows:
                data = self._row(row)
                try:
                    self.path_for(data).unlink(missing_ok=True)
                except Exception:
                    pass
            result = db.execute(f"DELETE FROM files WHERE id IN ({placeholders})", ids)
            deleted = result.rowcount
        return deleted

    def delete_for_chats(self, chats: list[str]) -> int:
        ids = []
        for chat in chats:
            if not chat:
                continue
            with self._database() as db:
                rows = db.execute("SELECT id FROM files WHERE chat=?", (chat,)).fetchall()
            ids.extend(row["id"] for row in rows)
        return self.delete(ids)

    def validate_upload(self, filename: str, data: bytes) -> tuple[str, str]:
        name = Path(str(filename or "").replace("\\", "/")).name
        if not name or "." not in name:
            raise UserError("请选择带正确扩展名的课程资料或成绩表。")
        ext = name.rsplit(".", 1)[-1].lower()
        if ext not in UPLOAD_EXTENSIONS:
            raise UserError("仅支持 JPG、JPEG、PNG、DOCX、PPTX、XLSX、PDF、TXT、MD、CSV 文件。")
        if not data or len(data) > MAX_UPLOAD_SIZE:
            raise UserError("请选择非空且小于 20 MB 的文件。")
        if ext in {"docx", "pptx", "xlsx", "pdf"} | IMAGE_TYPES:
            with temp_dir(self.work, "upload-") as folder:
                temp = Path(folder) / f"upload.{ext}"
                temp.write_bytes(data)
                if ext not in IMAGE_TYPES:
                    validate_file(temp, ext)
                text = extract_text(temp, ext)
                if not text.strip() and ext in IMAGE_TYPES | {"pdf"}:
                    raise UserError("未识别到可读文字，请上传更清晰的图片或扫描件。")
        else:
            try:
                text = data.decode("utf-8-sig")
            except UnicodeError as exc:
                raise UserError("文本文件须为 UTF-8 编码。") from exc
            if "\x00" in text:
                raise UserError("文件格式与扩展名不符，已拒绝读取。")
        return ext, checked_text(text)
