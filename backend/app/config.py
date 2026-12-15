from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ToolCfg(BaseModel):
    name: str
    transport: str | None = None
    command: str | None = None
    args: list[str] = Field(default_factory=list)
    description: str | None = None
class ToolsCfg(BaseModel):
    real: list[ToolCfg] = Field(default_factory=list)
    mocked: list[ToolCfg] = Field(default_factory=list)
class KnowledgeCfg(BaseModel):
    enabled: bool = False
    top_k: int = 8
class EscalationCfg(BaseModel):
    label: str = "Manual review required"
    note: str = ""
    queue: str = "account-intelligence-review"
class GovernanceCfg(BaseModel):
    confidence_threshold: float = 0.6
    require_citation: bool = True
    always_escalate_topics: list[str] = Field(default_factory=list)
    escalation: EscalationCfg = Field(default_factory=EscalationCfg)
class SuccessMetric(BaseModel):
    description: str = ""
    target: float = 0.85
class AgentSpec(BaseModel):
    name: str
    catalogue_ref: str = ""
    archetype: Literal["Extractor","Validator","Advisor","Sentinel","Copilot","Orchestrator"] = "Orchestrator"
    tagline: str = ""
    autonomy: Literal["Suggest","Approve-to-Act"] = "Suggest"
    risk: Literal["Low","Medium","High"] = "Medium"
    surface: Literal["chat","dashboard"] = "dashboard"
    success_metric: SuccessMetric = Field(default_factory=SuccessMetric)
    knowledge: KnowledgeCfg = Field(default_factory=KnowledgeCfg)
    tools: ToolsCfg = Field(default_factory=ToolsCfg)
    governance: GovernanceCfg = Field(default_factory=GovernanceCfg)
    out_of_scope: list[str] = Field(default_factory=list)
    suggested_prompts: list[str] = Field(default_factory=list)
    renderers: list[str] = Field(default_factory=lambda: ["answer","citations"])
    data_notice: str = ""
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    agent_mode: Literal["offline","live"] = "offline"
    port: int = 8080
    searxng_base_url: str = "http://localhost:8080"
    searxng_timeout_seconds: float = 20
    max_search_results: int = 8
    max_fetch_bytes: int = 5_000_000
    database_path: str = "data/agent2.db"
    fetch_timeout_seconds: float = 20

def _spec_path() -> Path:
    env=os.getenv("AGENT_CONFIG_PATH")
    if env: return Path(env)
    for parent in Path(__file__).resolve().parents:
        candidate=parent/"agent.yaml"
        if candidate.exists(): return candidate
    raise FileNotFoundError("agent.yaml not found")
@lru_cache
def get_spec() -> AgentSpec:
    return AgentSpec.model_validate(yaml.safe_load(_spec_path().read_text(encoding="utf-8")))
@lru_cache
def get_settings() -> Settings: return Settings()
