from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionContentPartParam

from app.config import Settings
from app.schemas import SolveTextRequest, SolveTextResponse
from app.services.file_parser import ParsedFiles

ANSWER_LANGUAGE = """По умолчанию пиши готовый ответ на русском языке, включая заголовки,
пояснения и выводы. Это правило действует и для англоязычных источников и изображений.
Другой язык используй только для части работы, которая этого требует: например,
сообщение по английскому языку напиши на английском. Перевод и словарь добавь,
только если их просит задание."""

FORMATS = {
    "report": "Напиши связное сообщение с конкретными фактами и кратким выводом.",
    "essay": "Сформулируй тезис, подкрепи его примерами и сделай вывод.",
    "qa": "Ответь по порядку на каждый заданный вопрос.",
    "table": "Составь Markdown-таблицу с заголовками столбцов.",
    "summary": "Дай краткий конспект, выделив основные мысли.",
    "other": "Следуй форме и объёму, указанным в задании.",
}


async def solve_text(
    task: SolveTextRequest, client: AsyncOpenAI, model: str
) -> SolveTextResponse:
    prompt = f"""Ты выполняешь письменную работу ученика {task.grade} класса школы РФ.
Выполни только task_description. Исходное домашнее задание даёт контекст.
Пиши по существу естественным школьным языком.
Начни сразу с текста ответа в Markdown. Никаких вступлений «Конечно!»,
«Вот ваше сообщение:», заключений «Надеюсь, это поможет» или обращений к заказчику.
{FORMATS[task.output_format]}"""
    return await complete(client, model, prompt, task.model_dump_json())


async def solve_attachment_task(
    subject_name: str,
    description: str,
    subtask_title: str | None,
    parsed_files: ParsedFiles,
    settings: Settings,
    client: AsyncOpenAI,
) -> SolveTextResponse:
    prompt = """Реши все задания из прикреплённых файлов с учётом предмета и текста ДЗ.
Оформи ответ в Markdown по номерам заданий, без вступлений. Если текст на фото
нечитаем, укажи, какую часть не удалось прочитать. Не выдумывай условие."""
    text = f"Предмет: {subject_name}\nДЗ: {description}\nПодзадача: {subtask_title or description}\n\n{parsed_files.text}"
    model = settings.llm_solver_model or settings.llm_model
    if not parsed_files.images:
        return await complete(client, model, prompt, text)
    parts: list[ChatCompletionContentPartParam] = [{"type": "text", "text": text}]
    for url in parsed_files.images:
        parts.append({"type": "image_url", "image_url": {"url": url}})
    return await complete(client, settings.llm_vision_model or model, prompt, parts)


async def complete(
    client: AsyncOpenAI,
    model: str,
    prompt: str,
    user_content: str | list[ChatCompletionContentPartParam],
) -> SolveTextResponse:
    response = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": f"{prompt}\n{ANSWER_LANGUAGE}"},
            {"role": "user", "content": user_content},
        ],
    )
    content = response.choices[0].message.content if response.choices else None
    if not content or not content.strip():
        raise ValueError("Пустой ответ LLM")
    return SolveTextResponse(content=content.strip(), model=response.model or model)
