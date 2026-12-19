from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Material(BaseModel):
    name: str
    link: str | None = None


class HomeworkItem(BaseModel):
    id: str | None = None
    subject_name: str
    description: str
    issue_date: date | None = None
    plan_ready_date: date | None = None
    materials: list[Material] = Field(default_factory=list)


class TaskType(StrEnum):
    gdz_lookup = "gdz_lookup"
    attachment_task = "attachment_task"
    generate_text = "generate_text"
    ignore = "ignore"


class TextbookRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page: int | None = Field(
        description="Номер страницы после «стр.» или «с.», иначе null."
    )
    paragraph: str | None = Field(
        description="Обозначение параграфа после «§», «п.» или «параграф», иначе null."
    )
    numbers: list[str] = Field(
        description=(
            "Номера упражнений, задач и вопросов после №, упр., в., вопр., зад. "
            "Каждый номер отдельной строкой в исходном порядке; если номеров нет, верни []."
        )
    )


class Subtask(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str
    reason: str


class TextbookTask(Subtask):
    type: Literal[TaskType.gdz_lookup]
    textbook_ref: TextbookRef


class AttachmentTask(Subtask):
    type: Literal[TaskType.attachment_task]


class RoutedAttachment(AttachmentTask):
    needs_manual_upload: bool


OutputFormat = Literal["report", "essay", "table", "qa", "summary", "other"]


class SolveTextRequest(BaseModel):
    subject: str
    homework_description: str
    task_description: str = Field(min_length=1)
    output_format: OutputFormat
    grade: int = 11


class SolveTextResponse(BaseModel):
    content: str
    model: str


class WritingTask(Subtask):
    type: Literal[TaskType.generate_text]
    output_format: OutputFormat


class IgnoredTask(Subtask):
    type: Literal[TaskType.ignore]


class Classification(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subtasks: list[TextbookTask | AttachmentTask | WritingTask | IgnoredTask]


class RoutedHomework(BaseModel):
    homework: HomeworkItem
    subtasks: list[TextbookTask | RoutedAttachment | WritingTask | IgnoredTask]


class GdzLookupRequest(BaseModel):
    subject_name: str
    description: str
    textbook_url: str | None = None
    section_path: list[str] | None = None
    items: list[str] | None = None
    page_offset: int = 0


class GdzItemSolution(BaseModel):
    item: str
    source_url: str | None = None
    images: list[str] = Field(default_factory=list)
    text: str | None = None
    error: str | None = None


class GdzLookupResponse(BaseModel):
    textbook_url: str
    resolved_section: list[str] | None = None
    prev_section: list[str] | None = None
    next_section: list[str] | None = None
    available_sections: list[list[str]]
    solutions: list[GdzItemSolution] = Field(default_factory=list)
    warning: str | None = None
