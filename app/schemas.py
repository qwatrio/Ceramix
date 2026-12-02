from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


class UserOut(BaseModel):
    id: UUID
    username: str
    full_name: str
    role: str
    department: str

    model_config = ConfigDict(from_attributes=True)


class LoginOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut


class BatchListItem(BaseModel):
    id: UUID
    number: str
    product_code: str
    product_name: str
    format: str
    surface: str
    line: str
    status: str
    current_step: str | None
    completed_steps: int
    total_steps: int
    warnings: int
    started_at: datetime | None


class StepOut(BaseModel):
    id: UUID
    sequence: int
    title: str
    step_type: str
    status: str
    instructions: str
    mandatory: bool
    planned: dict[str, Any]
    actual: dict[str, Any]
    started_at: datetime | None
    completed_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class BatchDetail(BaseModel):
    id: UUID
    number: str
    product_code: str
    product_name: str
    format: str
    surface: str
    line: str
    status: str
    started_at: datetime | None
    steps: list[StepOut]


class CompleteStepIn(BaseModel):
    actual: dict[str, float]

    model_config = ConfigDict(allow_inf_nan=False)


class IssueIn(BaseModel):
    batch_id: UUID
    step_id: UUID | None = None
    category: str = Field(min_length=2, max_length=60)
    severity: Literal["warning", "critical"]
    description: str = Field(min_length=5, max_length=2000)


class EventOut(BaseModel):
    id: UUID
    batch_id: UUID
    step_id: UUID | None
    batch_number: str
    event_type: str
    severity: str
    message: str
    actor: str
    created_at: datetime


class EquipmentOut(BaseModel):
    id: UUID
    name: str
    line: str
    state: str
    telemetry: dict[str, Any]
    measured_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DashboardOut(BaseModel):
    active_batches: int
    attention_batches: int
    awaiting_lab: int
    completed_today: int
    latest_events: list[EventOut]
