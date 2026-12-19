from base64 import b64encode
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pymupdf as fitz
from docx import Document
from docx.table import Table
from fastapi import UploadFile
from pydantic import BaseModel, Field

from app.config import Settings


class ParsedFiles(BaseModel):
    text: str
    images: list[str] = Field(default_factory=list)


def image_url(data: bytes, mime: str) -> str:
    return f"data:image/{mime};base64,{b64encode(data).decode('ascii')}"


def parse_files(files: list[UploadFile], settings: Settings) -> ParsedFiles:
    if not 1 <= len(files) <= settings.attachment_max_files:
        raise ValueError(f"Выберите от 1 до {settings.attachment_max_files} файлов.")
    text = []
    images = []
    for file in files:
        name = file.filename or "Без имени"
        ext = Path(name).suffix.lower()
        data = file.file.read(settings.attachment_max_bytes + 1)
        if not data:
            raise ValueError(f"Пустой файл: {name}")
        if len(data) > settings.attachment_max_bytes:
            raise ValueError(
                f"{name}: максимум {settings.attachment_max_bytes // 1024**2} МБ."
            )
        lines = []
        if ext in {".txt", ".md"}:
            lines.append(data.decode("utf-8", errors="replace"))
        elif ext == ".docx":
            try:
                stream = BytesIO(data)
                with ZipFile(stream) as archive:
                    size = sum(entry.file_size for entry in archive.infolist())
                if size > settings.attachment_max_docx_unpacked_bytes:
                    raise ValueError("Слишком большой распакованный DOCX")
                for block in Document(stream).iter_inner_content():
                    if isinstance(block, Table):
                        lines.extend(
                            " | ".join(c.text.strip() for c in row.cells)
                            for row in block.rows
                        )
                    elif block.text.strip():
                        lines.append(block.text.strip())
            except Exception as exc:
                raise ValueError(f"Не удалось прочитать DOCX: {name}") from exc
        elif ext == ".pdf":
            try:
                with fitz.open(stream=data, filetype="pdf") as doc:
                    if len(doc) > settings.attachment_max_pages:
                        raise ValueError(
                            f"{name}: максимум {settings.attachment_max_pages} страниц."
                        )
                    for page in doc:
                        page_text = page.get_text("text").strip()
                        if len(page_text) >= 40:
                            lines.append(page_text)
                        else:
                            if (
                                page.rect.get_area() * (150 / 72) ** 2
                                > settings.attachment_max_page_pixels
                            ):
                                raise ValueError(
                                    f"{name}: слишком большая страница для обработки."
                                )
                            png = page.get_pixmap(dpi=150).tobytes("png")
                            images.append(image_url(png, "png"))
                            lines.append(
                                f"Страница {page.number + 1}: изображение {len(images)}."
                            )
            except (RuntimeError, fitz.FileDataError) as exc:
                raise ValueError(f"Не удалось прочитать PDF: {name}") from exc
        elif ext in {".jpg", ".jpeg", ".png", ".webp"}:
            images.append(image_url(data, "jpeg" if ext == ".jpg" else ext[1:]))
            lines.append(f"Изображение {len(images)}.")
        else:
            raise ValueError(f"Неподдерживаемый формат: {name}")
        content = "\n".join(lines).strip()
        if not content:
            raise ValueError(f"Файл без содержимого: {name}")
        text.append(f"{name}\n{content}")
    return ParsedFiles(text="\n\n".join(text), images=images)
