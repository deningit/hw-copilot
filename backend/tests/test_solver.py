import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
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
        for text in ("11 класса", "английском", "Конечно!", hint)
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
