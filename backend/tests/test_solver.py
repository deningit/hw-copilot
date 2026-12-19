import json
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from docx import Document
from fastapi.testclient import TestClient
from openai import APITimeoutError, InternalServerError, RateLimitError

from app.main import app

TASK = {
    "subject": "Иностранный (английский) язык",
    "homework_description": "Повторить лексику. Подготовить сообщение.",
    "task_description": "Написать сообщение о Лондоне.",
    "output_format": "report",
}


@pytest.fixture
def solver(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MODEL", "router-model")
    monkeypatch.setenv("LLM_SOLVER_MODEL", "")
    client = MagicMock()
    create = AsyncMock()
    client.chat.completions.create = create
    factory = MagicMock()
    factory.return_value.__aenter__.return_value = client
    monkeypatch.setattr("app.main.AsyncOpenAI", factory)
    with TestClient(app) as api:
        yield api, create


@pytest.mark.parametrize(
    ("model", "fmt", "hint"),
    [
        ("solver-model", "report", "сообщение"),
        ("", "essay", "тезис"),
        ("", "table", "Markdown-таблицу"),
        ("", "qa", "каждый заданный вопрос"),
        ("", "summary", "конспект"),
        ("", "other", "объёму"),
    ],
)
def test_solve_text(solver, monkeypatch, model, fmt, hint):
    api, create = solver
    monkeypatch.setenv("LLM_SOLVER_MODEL", model)
    create.return_value = SimpleNamespace(
        model="served-model",
        choices=[
            SimpleNamespace(message=SimpleNamespace(content="London is the capital."))
        ],
    )
    payload = {**TASK, "output_format": fmt}
    response = api.post("/api/solve/text", json=payload)
    assert response.status_code == 200
    assert response.json() == {
        "content": "London is the capital.",
        "model": "served-model",
    }
    args = create.await_args.kwargs
    assert args["model"] == (model or "router-model")
    system, user = args["messages"]
    assert system["role"] == "system"
    assert all(
        text in system["content"]
        for text in ("11 класса", "на русском языке", "английском", "Конечно!", hint)
    )
    assert json.loads(user["content"]) == {**payload, "grade": 11}


@pytest.mark.parametrize("status", [429, 502, 504])
def test_solver_provider_errors(solver, status):
    api, create = solver
    request = httpx.Request("POST", "https://example.test/completions")
    if status == 504:
        create.side_effect = APITimeoutError(request=request)
    else:
        error = RateLimitError if status == 429 else InternalServerError
        create.side_effect = error(
            "provider error",
            response=httpx.Response(status, request=request),
            body=None,
        )
    assert api.post("/api/solve/text", json=TASK).status_code == status


@pytest.mark.parametrize("with_image", [True, False])
def test_solve_attachment(solver, monkeypatch, with_image):
    api, create = solver
    monkeypatch.setenv("LLM_SOLVER_MODEL", "text")
    monkeypatch.setenv("LLM_VISION_MODEL", "vision")
    doc = Document()
    doc.add_paragraph("Example exercise")
    stream = BytesIO()
    doc.save(stream)
    files = [("files", ("lesson.docx", stream.getvalue()))]
    if with_image:
        files.append(("files", ("photo.webp", b"photo")))
    create.return_value = SimpleNamespace(
        model="served",
        choices=[SimpleNamespace(message=SimpleNamespace(content="Answer"))],
    )
    r = api.post(
        "/api/solve/attachment",
        data={
            "subject_name": "Math",
            "description": "Homework",
            "subtask_title": "Edited task",
        },
        files=files,
    )
    assert r.status_code == 200
    assert r.json() == {"content": "Answer", "model": "served"}
    call = create.await_args.kwargs
    assert call["model"] == ("vision" if with_image else "text")
    assert "на русском языке" in call["messages"][0]["content"]
    content = call["messages"][1]["content"]
    if with_image:
        assert content[1] == {
            "type": "image_url",
            "image_url": {"url": "data:image/webp;base64,cGhvdG8="},
        }
        content = content[0]["text"]
    assert "Example exercise" in content and "Edited task" in content


@pytest.mark.parametrize(("filename", "data"), [("x.exe", b"x"), ("empty.txt", b"")])
def test_invalid_attachment(solver, filename, data):
    api, create = solver
    r = api.post(
        "/api/solve/attachment",
        data={"subject_name": "Math", "description": "Homework"},
        files={"files": (filename, data)},
    )
    assert r.status_code == 400
    assert filename in r.json()["detail"]
    create.assert_not_awaited()
