from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

AVAILABLE_AGENT_TOOLS = {"github_read", "spreadsheet_read", "web_search", "memory_read"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class PermissionLevel(StrEnum):
    ASK_FIRST = "ask_first"
    CONTROLLED_ACCESS = "controlled_access"
    FULL_ACCESS = "full_access"


class RunStatus(StrEnum):
    QUEUED = "queued"
    PLANNING = "planning"
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    COMPLETED = "completed"
    COMPLETED_WITH_ERRORS = "completed_with_errors"
    FAILED = "failed"
    CANCELLED = "cancelled"
    INTERRUPTED = "interrupted"


class TaskStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    DONE = "done"
    ERROR = "error"
    BLOCKED = "blocked"
    DENIED = "denied"
    CANCELLED = "cancelled"


class AgentDefinition(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    id: str = Field(default_factory=lambda: str(uuid4()))
    name: str = Field(min_length=1, max_length=60)
    role: str = Field(min_length=1, max_length=120)
    persona: str = Field(default="", max_length=8000)
    provider: str = "ollama"
    model: str = "qwen3:8b"
    tools: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    memory_scope: str = "individual"
    permission_level: PermissionLevel = PermissionLevel.ASK_FIRST
    output_format: str = "Markdown"
    created_at: str = Field(default_factory=utc_now)

    @field_validator("tools")
    @classmethod
    def validate_tools(cls, tools: list[str]) -> list[str]:
        unknown = set(tools) - AVAILABLE_AGENT_TOOLS
        if unknown:
            raise ValueError(f"Unknown tools: {', '.join(sorted(unknown))}")
        return list(dict.fromkeys(tools))

    @field_validator("provider")
    @classmethod
    def validate_provider(cls, provider: str) -> str:
        if provider not in {"ollama", "openai", "openai-compatible", "google-genai"}:
            raise ValueError("Provider must be ollama, openai, openai-compatible, or google-genai.")
        return provider

    @field_validator("memory_scope")
    @classmethod
    def validate_memory_scope(cls, scope: str) -> str:
        if scope not in {"individual", "room", "project", "user"}:
            raise ValueError("Memory scope must be individual, room, project, or user.")
        return scope


class AgentCreate(BaseModel):
    description: str = Field(min_length=8, max_length=2000)
    provider: str | None = None
    model: str | None = None


class RoomDefinition(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    name: str = Field(min_length=1, max_length=80)
    topic: str = ""
    member_ids: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=utc_now)


class RoomUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    topic: str = Field(default="", max_length=1000)
    member_ids: list[str] = Field(default_factory=list)


class RoomMessage(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    room_id: str
    author_type: str = Field(pattern=r"^(user|agent|system)$")
    author_id: str
    author_name: str
    content: str = Field(min_length=1, max_length=20000)
    run_id: str | None = None
    task_id: str | None = None
    created_at: str = Field(default_factory=utc_now)


class RoomMessageCreate(BaseModel):
    content: str = Field(min_length=4, max_length=12000)


class AgentMessage(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    agent_id: str
    author_type: str = Field(pattern=r"^(user|agent)$")
    author_id: str
    author_name: str
    content: str = Field(min_length=1, max_length=20000)
    run_id: str | None = None
    created_at: str = Field(default_factory=utc_now)


class TaskRecord(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    title: str
    description: str
    assigned_agent_id: str
    skill: str
    depends_on: list[str] = Field(default_factory=list)
    status: TaskStatus = TaskStatus.PENDING
    approval_required: bool = False
    output: str | None = None
    error: str | None = None
    started_at: str | None = None
    completed_at: str | None = None
    attempts: int = 0
    usage: dict[str, int] = Field(default_factory=dict)
    estimated_cost_usd: float | None = Field(default=None, ge=0)


class RunCreate(BaseModel):
    request: str = Field(min_length=4, max_length=12000)
    project_id: str = "default"
    room_id: str | None = None
    agent_id: str | None = None
    permission_level: PermissionLevel = PermissionLevel.ASK_FIRST
    mock: bool | None = None
    attachment_id: str | None = None
    timeout_seconds: int = Field(default=180, ge=10, le=1800)


class RunRecord(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    request: str
    project_id: str
    room_id: str | None = None
    agent_id: str | None = None
    permission_level: PermissionLevel
    mock: bool
    status: RunStatus = RunStatus.QUEUED
    tasks: list[TaskRecord] = Field(default_factory=list)
    output: str | None = None
    error: str | None = None
    created_at: str = Field(default_factory=utc_now)
    started_at: str | None = None
    completed_at: str | None = None
    attachment_id: str | None = None
    timeout_seconds: int = 180
    usage: dict[str, int] = Field(default_factory=dict)
    estimated_cost_usd: float | None = Field(default=None, ge=0)


class ApprovalRecord(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    run_id: str
    task_id: str
    action: str
    preview: str
    status: str = "pending"
    reason: str = "An external or sensitive action requires human approval."
    created_at: str = Field(default_factory=utc_now)
    decided_at: str | None = None
    decision_note: str | None = None


class ApprovalDecision(BaseModel):
    approve: bool
    note: str | None = Field(default=None, max_length=1000)


class MemoryWrite(BaseModel):
    content: str = Field(max_length=20000)
    reason: str = Field(default="Updated by user", max_length=1000)


class WorkflowCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    request: str = Field(min_length=4, max_length=12000)
    interval_minutes: int = Field(ge=1, le=525600)
    permission_level: PermissionLevel = PermissionLevel.ASK_FIRST


class WorkflowRecord(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    name: str
    request: str
    interval_minutes: int
    permission_level: PermissionLevel
    active: bool = True
    created_at: str = Field(default_factory=utc_now)
    next_run_at: str = Field(default_factory=utc_now)
    last_run_id: str | None = None
    last_error: str | None = None


class ModelConfig(BaseModel):
    provider: str
    model: str
    ollama_base_url: str | None = None
    configured: bool


class ModelConfigUpdate(BaseModel):
    provider: str = Field(pattern=r"^(ollama|openai|openai-compatible|google-genai)$")
    model: str = Field(min_length=1, max_length=120)
    ollama_base_url: str | None = None
    fallback_provider: str | None = Field(default=None, pattern=r"^(ollama|openai|openai-compatible|google-genai)$")
    fallback_model: str | None = Field(default=None, min_length=1, max_length=120)
    input_cost_usd_per_million: float | None = Field(default=None, ge=0)
    output_cost_usd_per_million: float | None = Field(default=None, ge=0)

    @field_validator("fallback_model")
    @classmethod
    def require_fallback_provider(cls, model: str | None, info):
        if model and not info.data.get("fallback_provider"):
            raise ValueError("Choose a fallback provider when setting a fallback model.")
        return model


class SlackActionPreview(BaseModel):
    channel: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=20000)


class GithubInspectRequest(BaseModel):
    url: str


class IntegrationStatus(BaseModel):
    id: str
    name: str
    state: str
    mode: str
    required_env: list[str] = Field(default_factory=list)
    description: str


JsonObject = dict[str, Any]
