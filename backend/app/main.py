import asyncio
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from openai import APITimeoutError, AsyncOpenAI, OpenAIError, RateLimitError

from app.config import Settings
from app.schemas import HomeworkItem, RoutedHomework
from app.services.router import route_homework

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
        yield client


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/route")
async def route(
    items: list[HomeworkItem],
    settings: Config,
    client: Annotated[AsyncOpenAI, Depends(get_client)],
) -> list[RoutedHomework]:
    try:
        results = []
        for item in items:
            async with asyncio.timeout(settings.llm_timeout_seconds):
                results.append(await route_homework(item, client, settings.llm_model))
        return results
    except (APITimeoutError, TimeoutError) as exc:
        raise HTTPException(504, "Истекло время ожидания ответа LLM") from exc
    except RateLimitError as exc:
        raise HTTPException(429, "Превышен лимит запросов LLM") from exc
    except (OpenAIError, ValueError) as exc:
        raise HTTPException(502, "Не удалось получить разметку от LLM") from exc
