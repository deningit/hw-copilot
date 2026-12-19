from io import BytesIO

import pymupdf as fitz
import pytest
from docx import Document
from fastapi import UploadFile

from app.config import Settings
from app.services.file_parser import parse_files


def upload(name, data):
    return UploadFile(filename=name, file=BytesIO(data))


def test_docx_and_markdown():
    doc = Document()
    doc.add_paragraph("Задача")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "А"
    table.cell(0, 1).text = "Б"
    data = BytesIO()
    doc.save(data)
    parsed = parse_files(
        [upload("test.docx", data.getvalue()), upload("a.md", b"# A")], Settings()
    )
    assert "Задача\nА | Б" in parsed.text
    assert "# A" in parsed.text
    assert not parsed.images


def test_mixed_pdf():
    with fitz.open() as pdf:
        pdf.new_page().insert_text(
            (20, 20), "Solve the following exercises and explain your answers."
        )
        pdf.new_page(width=100, height=100)
        data = pdf.tobytes()
    parsed = parse_files([upload("a.pdf", data)], Settings())
    assert "following exercises" in parsed.text
    assert len(parsed.images) == 1
    assert parsed.images[0].startswith("data:image/png;base64,")


def test_limits():
    with pytest.raises(ValueError, match="файлов"):
        parse_files([upload("a.txt", b"a")] * 6, Settings())
    with pytest.raises(ValueError, match="максимум"):
        parse_files([upload("a.txt", b"1234")], Settings(attachment_max_bytes=3))
    with fitz.open() as pdf:
        for _ in range(6):
            pdf.new_page()
        with pytest.raises(ValueError, match="страниц"):
            parse_files([upload("a.pdf", pdf.tobytes())], Settings())
