from openai import AsyncOpenAI

from app.schemas import SolveTextRequest, SolveTextResponse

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
Пиши по существу естественным школьным языком. Соблюдай язык задания.
По предмету «Иностранный (английский) язык» дай готовое сообщение на английском,
даже если инструкция на русском. Перевод или словарь добавь только по явной просьбе.
Начни сразу с текста ответа в Markdown. Никаких вступлений «Конечно!»,
«Вот ваше сообщение:», заключений «Надеюсь, это поможет» или обращений к заказчику.
{FORMATS[task.output_format]}"""
    response = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": task.model_dump_json()},
        ],
    )
    content = response.choices[0].message.content if response.choices else None
    if not content or not content.strip():
        raise ValueError("Пустой ответ LLM")
    return SolveTextResponse(content=content.strip(), model=response.model or model)
