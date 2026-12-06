"""Shared evidence, verification, and escalation schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class EvidenceItem(BaseModel):
    """Canonical source-level citation contract."""

    document_id: str
    document_version: str = "1.0"
    filename: str
    page: int | None = None
    row_id: str | None = None
    column: str | None = None
    char_start: int | None = None
    char_end: int | None = None
    quote: str
    role: str = "supporting_evidence"
    document_hash: str
    extraction_method: str = "deterministic_parser"
    claimed_value: float | str | bool | None = None


class EvidenceValidationResult(BaseModel):
    """Independent verification outcome for a single EvidenceItem."""

    evidence_index: int
    document_id: str
    filename: str
    file_exists: bool
    hash_matches: bool
    location_exists: bool
    verbatim_match: bool
    whitespace_normalized_match: bool
    value_consistent: bool | None = None
    relevance_score: float = Field(default=0.0, ge=0.0, le=1.0)
    status: Literal[
        "verified_verbatim",
        "verified_normalized",
        "mismatch",
        "missing_source",
        "invalid_location",
        "value_inconsistent",
    ]
    details: str = ""


class RfiDraft(BaseModel):
    """Targeted draft Request for Information for unresolved findings."""

    rfi_id: str
    subject: str
    affected_record_id: str
    affected_record_type: str
    requirement_id: str
    missing_parameter: str
    question: str
    responsible_party: str | None = None
    required_evidence: str
    operational_consequence: str
    priority: Literal["HIGH", "MEDIUM", "LOW"] = "HIGH"
    status: Literal["DRAFT", "ACKNOWLEDGED", "RESOLVED"] = "DRAFT"


class EscalationInfo(BaseModel):
    """Human escalation details attached to unresolved or risky findings."""

    reason: str
    rfi_draft: RfiDraft | None = None


class FindingContract(BaseModel):
    """Standardized finding envelope enforcing provenance and uncertainty."""

    finding_id: str
    status: Literal["SATISFIED", "VIOLATED", "UNRESOLVED"]
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    confidence_type: Literal["calibrated", "heuristic_raw"] = "heuristic_raw"
    evidence: list[EvidenceItem] = Field(default_factory=list)
    evidence_validations: list[EvidenceValidationResult] = Field(default_factory=list)
    reasoning_trace: list[str] = Field(default_factory=list)
    evidence_validation_status: Literal[
        "pending",
        "verified_verbatim",
        "verified_normalized",
        "failed",
        "partial",
    ] = "pending"
    escalate: bool = False
    escalation: EscalationInfo | None = None
