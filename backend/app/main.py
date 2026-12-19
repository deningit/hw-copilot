import asyncio
from collections.abc import AsyncIterator
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from openai import APITimeoutError, AsyncOpenAI, OpenAIError, RateLimitError

from app.config import Settings
from app.schemas import (
    GdzLookupRequest,
    GdzLookupResponse,
    HomeworkItem,
    RoutedHomework,
    SolveTextRequest,
    SolveTextResponse,
)
from app.services.file_parser import parse_files
from app.services.gdz import lookup
from app.services.router import route_homework
from app.services.solver import solve_attachment_task, solve_text

app = FastAPI(title="HW Copilot")
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=Settings().cors_origin_regex,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
Config = Annotated[Settings, Depends(lambda: Settings())]


async def get_client(settings: Config) -> AsyncIterator[AsyncOpenAI]:
    if not settings.llm_api_key.get_secret_value():
        raise HTTPException(503, "Задайте LLM_API_KEY")
    async with AsyncOpenAI(
        api_key=settings.llm_api_key.get_secret_value(),
        base_url=settings.llm_base_url,
        timeout=settings.llm_timeout_seconds,
        max_retries=0,
    ) as client:
        try:
            yield client
        except (APITimeoutError, TimeoutError) as exc:
            raise HTTPException(504, "Истекло время ожидания ответа LLM") from exc
        except RateLimitError as exc:
            raise HTTPException(429, "Превышен лимит запросов LLM") from exc
        except (OpenAIError, ValueError) as exc:
            raise HTTPException(502, "Не удалось получить ответ от LLM") from exc


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/gdz/lookup")
async def gdz_lookup(request: GdzLookupRequest, settings: Config) -> GdzLookupResponse:
    async with httpx.AsyncClient(
        timeout=settings.gdz_timeout_seconds,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
        },
    ) as client:
        try:
            return await lookup(request, client, settings)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(
                502, "Не удалось загрузить оглавление с gdz.ru."
            ) from exc


@app.post("/api/route")
async def route(
    items: list[HomeworkItem],
    settings: Config,
    client: Annotated[AsyncOpenAI, Depends(get_client)],
) -> list[RoutedHomework]:
    results = []
    for item in items:
        async with asyncio.timeout(settings.llm_timeout_seconds):
            results.append(await route_homework(item, client, settings.llm_model))
    return results


@app.post("/api/solve/text")
async def solve(
    task: SolveTextRequest,
    settings: Config,
    client: Annotated[AsyncOpenAI, Depends(get_client)],
) -> SolveTextResponse:
    async with asyncio.timeout(settings.llm_timeout_seconds):
        return await solve_text(
            task, client, settings.llm_solver_model or settings.llm_model
        )


@app.post("/api/solve/attachment")
async def solve_attachment(
    subject_name: Annotated[str, Form()],
    description: Annotated[str, Form()],
    settings: Config,
    client: Annotated[AsyncOpenAI, Depends(get_client)],
    files: Annotated[list[UploadFile], File(default_factory=list)],
    subtask_title: Annotated[str | None, Form()] = None,
) -> SolveTextResponse:
    try:
        parsed = await run_in_threadpool(parse_files, files, settings)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    async with asyncio.timeout(settings.llm_timeout_seconds):
        return await solve_attachment_task(
            subject_name, description, subtask_title, parsed, settings, client
        )
