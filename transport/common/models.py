"""Единый контракт JSON всех уровней. Нумерация начинается с 1."""
import hashlib
import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


def paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r'\n[ \t]*\n', text.replace('\r\n', '\n').replace('\r', '\n').strip()) if p.strip()]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Identity(StrictModel):
    request_id: UUID = Field(description='UUID запроса, одинаковый на трёх уровнях')
    username: str = Field(min_length=1, max_length=40, pattern=r'^\S(?:[^\r\n]*\S)?$', description='Имя отправителя')
    send_time: datetime = Field(description='Время отправки исходного описания с часовым поясом')
    paragraphs_count: int = Field(ge=5, le=10, description='Число абзацев исходного описания')

    @model_validator(mode='after')
    def timezone_required(self):
        if self.send_time.tzinfo is None:
            raise ValueError('send_time должен содержать часовой пояс')
        return self


class DescriptionMessage(Identity):
    description: str = Field(min_length=1, max_length=30000, description='Описание из 5–10 абзацев, разделённых пустой строкой')

    @model_validator(mode='after')
    def count_matches(self):
        if len(paragraphs(self.description)) != self.paragraphs_count:
            raise ValueError('Число абзацев должно совпадать с paragraphs_count (от 5 до 10)')
        return self


class ParagraphIdentity(Identity):
    paragraph_number: int = Field(ge=1, le=10, description='Номер исходного абзаца')

    @model_validator(mode='after')
    def paragraph_in_range(self):
        if self.paragraph_number > self.paragraphs_count:
            raise ValueError('Номер абзаца больше paragraphs_count')
        return self


class Manifest(ParagraphIdentity):
    total_segments: int = Field(ge=0, le=1000, description='Число сегментов комментария; 0 при ошибке LLM')
    sha256: str = Field(pattern=r'^[a-f0-9]{64}$', description='SHA-256 UTF-8 комментария')
    error: bool = Field(default=False, description='Ошибка генерации')

    @model_validator(mode='after')
    def manifest_consistency(self):
        if self.error != (self.total_segments == 0):
            raise ValueError('total_segments=0 допускается только при error=true')
        return self


class Segment(ParagraphIdentity):
    segment_number: int = Field(ge=1, le=1000, description='Номер сегмента')
    total_segments: int = Field(ge=1, le=1000, description='Всего сегментов комментария')
    payload: str = Field(min_length=1, max_length=1000, description='Часть комментария, не более 1000 байт UTF-8')

    @model_validator(mode='after')
    def segment_valid(self):
        if self.segment_number > self.total_segments or len(self.payload.encode('utf-8')) > 1000:
            raise ValueError('Неверный номер либо размер сегмента больше 1000 байт')
        return self


class Review(ParagraphIdentity):
    comment: str = Field(max_length=1000000, description='Собранный комментарий; пустая строка при ошибке')
    error: bool = Field(description='Ошибка доставки или генерации')
    error_code: Literal['segment_loss', 'integrity', 'generation'] | None = Field(default=None, description='Причина ошибки')

    @model_validator(mode='after')
    def hide_error_payload(self):
        if self.error and (self.comment or self.error_code is None):
            raise ValueError('Ошибочный результат должен иметь пустой comment и код ошибки')
        if not self.error and (not self.comment or self.error_code is not None):
            raise ValueError('Успешный результат должен содержать комментарий без кода ошибки')
        return self


class StatusResponse(StrictModel):
    status: str = Field(description='Результат приёма запроса')


class AnalyzeResponse(StatusResponse):
    paragraphs_count: int = Field(ge=5, le=10)


class ErrorResponse(StrictModel):
    detail: str


def digest(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def split_utf8(text: str, limit: int = 1000) -> list[str]:
    if not 4 <= limit <= 1000:
        raise ValueError('Размер сегмента от 4 до 1000 байт')
    chunks, part, size = [], '', 0
    for char in text:
        n = len(char.encode('utf-8'))
        if size + n > limit:
            chunks.append(part)
            part, size = '', 0
        part += char
        size += n
    if part:
        chunks.append(part)
    return chunks
