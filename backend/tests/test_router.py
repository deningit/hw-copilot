import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.main import app, get_client
from app.schemas import Classification

ITEMS = json.loads(
    (Path(__file__).parent / "fixtures/sample_hw.json").read_text(encoding="utf-8")
)
EXPECTED = [
    [{"type": "ignore"}],
    [{"type": "ignore"}],
    [
        {
            "type": "gdz_lookup",
            "textbook_ref": {
                "page": None,
                "paragraph": None,
                "numbers": ["402", "403"],
            },
        }
    ],
    [
        {
            "type": "gdz_lookup",
            "textbook_ref": {"page": 132, "paragraph": None, "numbers": ["1", "7"]},
        }
    ],
    [
        {
            "type": "gdz_lookup",
            "textbook_ref": {"page": 103, "paragraph": None, "numbers": ["5"]},
        },
        {"type": "generate_text", "output_format": "report"},
    ],
    [{"type": "attachment_task"}],
    [{"type": "ignore"}],
]


def completion(tasks):
    parsed = Classification(
        subtasks=[
            {**task, "description": "Действие", "reason": "Причина выбора."}
            for task in tasks
        ]
    )
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(parsed=parsed))]
    )


@pytest.fixture
def mocked_api():
    client = MagicMock()
    parse = AsyncMock()
    client.beta.chat.completions.parse = parse
    app.dependency_overrides[get_client] = lambda: client
    try:
        with TestClient(app) as api:
            yield api, parse
    finally:
        del app.dependency_overrides[get_client]


def assert_routes(response):
    assert response.status_code == 200, response.text
    rows = response.json()
    assert len(rows) == len(ITEMS)
    for row, item, expected in zip(rows, ITEMS, EXPECTED, strict=True):
        assert row["homework"]["description"] == item["description"]
        tasks = {task["type"]: task for task in row["subtasks"]}
        assert len(row["subtasks"]) == len(expected)
        for spec in expected:
            task = tasks[spec["type"]]
            assert task["reason"].strip() and task["description"].strip()
            for key, value in spec.items():
                assert task[key] == value
    assert rows[5]["subtasks"][0]["needs_manual_upload"] is True


def test_route(mocked_api):
    api, parse = mocked_api
    parse.side_effect = [completion(tasks) for tasks in EXPECTED]
    assert_routes(api.post("/api/route", json=ITEMS))
    assert parse.await_count == 7
    for call in parse.await_args_list:
        assert call.kwargs["response_format"] is Classification
    payload = json.loads(parse.await_args_list[5].kwargs["messages"][1]["content"])
    assert payload["materials"] == ["task.docx"]


@pytest.mark.parametrize(
    ("links", "manual"),
    [
        (["https://example.org/task.docx"], False),
        (["http://example.org/file", "ftp://example.org/file"], True),
        (["https://"], True),
        ([None], True),
        ([], True),
    ],
)
def test_upload_flag(mocked_api, links, manual):
    api, parse = mocked_api
    parse.return_value = completion(EXPECTED[5])
    item = {
        **ITEMS[5],
        "materials": [{"name": "task.docx", "link": link} for link in links],
    }
    response = api.post("/api/route", json=[item])
    assert response.status_code == 200
    assert response.json()[0]["subtasks"][0]["needs_manual_upload"] is manual


@pytest.mark.parametrize(
    ("text", "page", "numbers", "expected_page", "expected_numbers"),
    [
        ("стр.132 в.1,7", None, [], 132, ["1", "7"]),
        ("С.78УПР.6", 79, [], 79, ["6"]),
        ("стр.103 вопр.5", None, ["4"], 103, ["4"]),
        ("§34 №402, 403 и зад.5", None, [], None, ["402", "403", "5"]),
    ],
)
def test_textbook_fallback(
    mocked_api, text, page, numbers, expected_page, expected_numbers
):
    api, parse = mocked_api
    ref = {"page": page, "numbers": numbers, "paragraph": None}
    parse.return_value = completion([{"type": "gdz_lookup", "textbook_ref": ref}])
    response = api.post(
        "/api/route", json=[{"subject_name": "История", "description": text}]
    )
    assert response.status_code == 200
    assert response.json()[0]["subtasks"][0]["textbook_ref"] == {
        "page": expected_page,
        "numbers": expected_numbers,
        "paragraph": None,
    }


@pytest.mark.parametrize(
    ("description", "model_task", "expected"),
    [
        (
            "Решить с листочка",
            {"type": "attachment_task"},
            {"type": "attachment_task", "needs_manual_upload": True},
        ),
        (
            "Решить оставшиеся задания",
            {
                "type": "gdz_lookup",
                "textbook_ref": {
                    "page": None,
                    "paragraph": None,
                    "numbers": [],
                },
            },
            {"type": "ignore", "reason": "не указаны номера или страница"},
        ),
        ("Заполнить базу данных в Access", {"type": "ignore"}, {"type": "ignore"}),
        (
            "Сделать в Excel по заданию из файла",
            {"type": "attachment_task"},
            {
                "type": "attachment_task",
                "needs_manual_upload": True,
            },
        ),
    ],
)
def test_classroom_tasks(mocked_api, description, model_task, expected):
    api, parse = mocked_api
    parse.return_value = completion([model_task])
    response = api.post(
        "/api/route", json=[{"subject_name": "Практика", "description": description}]
    )
    assert response.status_code == 200
    (task,) = response.json()[0]["subtasks"]
    assert {key: task[key] for key in expected} == expected


def test_extension_cors(mocked_api):
    api, _ = mocked_api
    origin = "chrome-extension://test-id"
    preflight = api.options(
        "/api/route",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == origin
    response = api.post("/api/route", json=[], headers={"Origin": origin})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin


def test_contracts(mocked_api):
    api, parse = mocked_api
    assert api.get("/health").json() == {"status": "ok"}
    assert api.post("/api/route", json=[{"subject_name": "История"}]).status_code == 422
    parse.assert_not_awaited()
    with pytest.raises(ValidationError):
        Classification(
            subtasks=[{"type": "gdz_lookup", "description": "№ 1", "reason": "Задача"}]
        )


@pytest.mark.skipif(
    not Settings().llm_api_key.get_secret_value(), reason="LLM_API_KEY не задан"
)
def test_integration_live_router():
    with TestClient(app) as api:
        assert_routes(api.post("/api/route", json=ITEMS))
