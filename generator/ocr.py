"""本地中英文 OCR。仅在遇到图片或扫描页时加载模型。"""
from functools import lru_cache
from pathlib import Path
from threading import Lock

from PIL import Image, ImageOps

from runtime_errors import UserError

_ocr_lock = Lock()
_pdf_lock = Lock()  # PDFium 不支持多线程同时调用


@lru_cache(maxsize=1)
def _engine():
    try:
        from rapidocr_onnxruntime import RapidOCR
        return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)
    except (ImportError, OSError) as exc:
        raise UserError("无法启动本机 OCR，请按 requirements.txt 安装依赖。") from exc


def recognize(image: Image.Image) -> str:
    image.thumbnail((2400, 2400))
    if image.mode in ("RGBA", "LA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        image = Image.new("RGB", rgba.size, "white")
        image.paste(rgba, mask=rgba.getchannel("A"))
    with _ocr_lock:
        lines, _ = _engine()(image.convert("RGB"))
    return "\n".join(line[1] for line in lines or [])


def image_text(path: Path, ext: str) -> str:
    try:
        with Image.open(path) as image:
            expected = "PNG" if ext == "png" else "JPEG"
            if image.format != expected:
                raise UserError("图片内容与扩展名不符，请上传真正的 JPG 或 PNG 文件。")
            if image.width * image.height > 32_000_000:
                raise UserError("图片超过 3200 万像素，请缩小后再上传。")
            return recognize(ImageOps.exif_transpose(image))
    except (OSError, Image.DecompressionBombError) as exc:
        raise UserError("无法打开图片，请检查图片格式、尺寸和完整性。") from exc


def pdf_pages(path: Path):
    from pypdf import PdfReader

    reader = PdfReader(path)
    if len(reader.pages) > 1000:
        raise UserError("PDF 超过 1000 页，请拆分后上传。")
    document = None
    try:
        for index, page in enumerate(reader.pages):
            text = (page.extract_text() or "").strip()
            # 扫描页有时只有页码或页眉属于文字层。
            if "/Contents" in page and len(text) < 80 and (not text or len(page.images)):
                import pypdfium2 as pdfium
                with _pdf_lock:
                    if document is None:
                        document = pdfium.PdfDocument(str(path))
                    pdf_page = document[index]
                    try:
                        scale = min(2.5, 2200 / max(pdf_page.get_size()))
                        bitmap = pdf_page.render(scale=scale)
                        image = bitmap.to_pil().copy()
                        bitmap.close()
                    finally:
                        pdf_page.close()
                detected = recognize(image)
                if detected:
                    text = detected if text in detected else text + "\n" + detected
            yield text
    finally:
        if document is not None:
            with _pdf_lock:
                document.close()
