from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from openai import AsyncOpenAI, OpenAIError

from app.config import Settings
from app.schemas import HomeworkItem, RoutedHomework
from app.services.router import route_homework

app = FastAPI(title="HW Copilot")
Config = Annotated[Settings, Depends(lambda: Settings())]


async def get_client(settings: Config) -> AsyncIterator[AsyncOpenAI]:
    if not settings.llm_api_key.get_secret_value():
        raise HTTPException(503, "Задайте LLM_API_KEY")
    async with AsyncOpenAI(
        api_key=settings.llm_api_key.get_secret_value(), base_url=settings.llm_base_url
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
        return [
            await route_homework(item, client, settings.llm_model) for item in items
        ]
    except (OpenAIError, ValueError) as exc:
        raise HTTPException(502, "Не удалось получить разметку от LLM") from exc
