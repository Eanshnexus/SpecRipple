"""Persistent asynchronous job and human review schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class JobStageProgress(BaseModel):
    """Checkpoint record for an individual pipeline stage."""

    stage: Literal["ingest", "delta", "impact", "recovery", "complete"]
    status: Literal["PENDING", "RUNNING", "COMPLETED", "FAILED"]
    started_at: str | None = None
    completed_at: str | None = None
    message: str = ""


class JobRecord(BaseModel):
    """Persistent asynchronous assessment job state."""

    job_id: str
    project_id: str
    idempotency_key: str
    status: Literal["QUEUED", "RUNNING", "COMPLETED", "FAILED"]
    current_stage: str = "ingest"
    stages: list[JobStageProgress] = Field(default_factory=list)
    error_reason: str | None = None
    created_at: str
    updated_at: str
    delta_result: dict[str, Any] | None = None
    impact_result: dict[str, Any] | None = None
    recovery_result: dict[str, Any] | None = None
    execution_metadata: dict[str, Any] = Field(default_factory=dict)


class HumanReviewUpdate(BaseModel):
    """Persisted human review decision (never silently overrides technical compliance)."""

    item_id: str
    item_type: Literal["RFI", "FINDING", "APPROVAL"]
    decision: Literal["PENDING", "ACKNOWLEDGED", "RFI_SENT_AUTHORIZED", "ESCALATED", "ENGINEERING_APPROVED"]
    reviewer_name: str = "Procurement Manager"
    notes: str = ""
    updated_at: str | None = None
