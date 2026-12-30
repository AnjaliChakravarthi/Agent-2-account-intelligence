from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    query: str
    company_name: str | None
    company_website: str | None
    search_results: list[dict[str, Any]]
    documents: list[dict[str, Any]]
    citations: list[dict[str, Any]]
    draft: str
    confidence: float
    needs_human: bool
    unresolved_reason: str | None
    raw: dict[str, Any]
    report: dict[str, Any]
    workflow_start: float
    timings: dict[str, float]
    official_domain: str | None
    search_status: str | None
