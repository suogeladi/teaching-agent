"""调用本机 LibreOffice 将 Word / PPT / Excel / DOCX 转换为 PDF，并严格校验输出。"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from generator.validation import validate_pdf
from generator.workspace import temp_dir
from runtime_errors import UserError

CONVERTIBLE = {".docx", ".pptx", ".xlsx"}


def find_libreoffice() -> Path | None:
    configured = os.getenv("LIBREOFFICE_PATH", "").strip()
    candidates: list[Path] = []
    if configured:
        candidates.append(Path(configured))
    for name in ("soffice", "soffice.exe", "libreoffice"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    candidates.extend([
        Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
        Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
        Path("/usr/bin/libreoffice"),
        Path("/usr/bin/soffice"),
        Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"),
    ])
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def convert_to_pdf(source: Path, destination: Path, work_dir: Path, timeout: float = 90.0) -> dict:
    source = Path(source)
    suffix = source.suffix.lower()
    if suffix not in CONVERTIBLE:
        raise UserError("PDF 转换仅支持 DOCX、PPTX 和 XLSX 文件。")
    tool = find_libreoffice()
    if tool is None:
        raise UserError("未检测到本机 LibreOffice，无法转换为 PDF。请安装 LibreOffice 或配置 LIBREOFFICE_PATH。")
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    with temp_dir(work_dir, "pdf-") as folder:
        temp = Path(folder)
        input_path = temp / f"input{suffix}"
        shutil.copyfile(source, input_path)
        out_dir = temp / "out"
        out_dir.mkdir()
        profile = temp / "profile"
        profile.mkdir()
        command = [
            str(tool),
            f"-env:UserInstallation={profile.resolve().as_uri()}",
            "--headless",
            "--norestore",
            "--nolockcheck",
            "--nodefault",
            "--convert-to",
            "pdf",
            "--outdir",
            str(out_dir),
            str(input_path),
        ]
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="mbcs" if os.name == "nt" else "utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise UserError("PDF 转换超时，请关闭占用文件的程序后重试。") from exc
        except OSError as exc:
            raise UserError("无法启动 LibreOffice 进行 PDF 转换，请检查安装路径。") from exc
        output = out_dir / "input.pdf"
        if completed.returncode != 0 or not output.is_file():
            detail = (completed.stderr or completed.stdout or "").strip()
            if detail:
                detail = detail.splitlines()[-1][:120]
            raise UserError("LibreOffice 未能生成 PDF，请检查源文件是否完整。" + (
                f"（{detail}）" if detail else ""))
        info = validate_pdf(output)
        data = output.read_bytes()
    staging = destination.parent / f".{destination.name}.{os.urandom(6).hex()}.part"
    try:
        staging.write_bytes(data)
        staging.replace(destination)
    finally:
        staging.unlink(missing_ok=True)
    return info
