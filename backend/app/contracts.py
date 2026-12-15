from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, HttpUrl, field_validator


class Citation(BaseModel):
    doc_id: str
    section: str | None = None
    snippet: str | None = None
    url: HttpUrl | None = None
class AgentRequest(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    company_name: str | None = Field(default=None, max_length=200)
    company_website: str | None = Field(default=None, max_length=500)
    context: dict[str, Any] = Field(default_factory=dict)
    @field_validator("company_name")
    @classmethod
    def clean_name(cls, value):
        return value.strip() if value else value
class ResultTable(BaseModel):
    columns: list[str]
    rows: list[list[str | int | float]]
class AgentResponse(BaseModel):
    answer_text: str
    citations: list[Citation] = Field(default_factory=list)
    confidence: float | None = None
    needs_human: bool = False
    suggested_next_action: str | None = None
    unresolved_reason: str | None = None
    table: ResultTable | None = None
    raw: dict[str, Any] | None = None
    trace_id: str | None = None
