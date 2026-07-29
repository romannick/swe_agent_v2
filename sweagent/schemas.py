from typing import Any, Literal
from pydantic import BaseModel, Field, ConfigDict

class ToolCall(BaseModel):
    model_config = ConfigDict(extra='allow')
    tool: str
    args: dict[str, Any] = Field(default_factory=dict)

class ArchitectFile(BaseModel):
    repo: str
    path: str
    reason: str = ''

class ArchitectRepoPlan(BaseModel):
    repo: str
    role: str = ''
    steps: list[str] = Field(default_factory=list)

class ArchitectResponse(BaseModel):
    status: str = 'ok'
    summary: str = ''
    repo_plan: list[ArchitectRepoPlan] = Field(default_factory=list)
    files_to_inspect: list[ArchitectFile] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)

class EngineerResponse(BaseModel):
    status: str = 'ok'
    thought: str = ''
    actions: list[ToolCall] = Field(default_factory=list)
    completed_steps: list[str] = Field(default_factory=list)
    summary: str = ''
    tests: str = ''

class ReviewerResponse(BaseModel):
    status: str = 'ok'
    approved: bool = False
    issues: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)

class PlanStep(BaseModel):
    id: str
    description: str
    repo: str | None = None
    target: str | None = None
    status: Literal['pending', 'in_progress', 'done', 'blocked'] = 'pending'
