"""Requirement and Delta Intelligence schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from specripple.schemas.evidence import EvidenceItem


class TechnicalRequirement(BaseModel):
    """Typed engineering requirement extracted from a specification or addendum."""

    requirement_id: str
    clause_number: str = ""
    clause_title: str = ""
    parameter: str
    rating_semantic: str = "generic"
    operator: Literal[">=", "<=", "==", "!=", "in", "required", "optional"]
    value: float | str | bool | None = None
    unit: str | None = None
    canonical_value: float | str | bool | None = None
    canonical_unit: str | None = None
    qualifiers: dict[str, Any] = Field(default_factory=dict)
    applies_to: list[str] = Field(default_factory=list)
    conditions: list[str] = Field(default_factory=list)
    document_id: str
    document_version: str = "1.0"
    precedence_rank: int = 0
    effective_date: str | None = None
    source_span: EvidenceItem
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class RequirementChange(BaseModel):
    """Aligned specification comparison result between original and revised docs."""

    change_id: str
    change_category: Literal[
        "MATERIAL",
        "EDITORIAL",
        "EQUIVALENT_REWRITE",
        "AMBIGUOUS",
    ]
    material_subtype: Literal[
        "TIGHTENED",
        "RELAXED",
        "INTRODUCED",
        "REMOVED",
        "MODIFIED",
        "COMPOUND",
        "CONFLICTING",
        "NONE",
    ] = "NONE"
    parameter: str
    rating_semantic: str = "generic"
    original_requirement: TechnicalRequirement | None = None
    revised_requirement: TechnicalRequirement | None = None
    alignment_score: float = Field(default=0.0, ge=0.0, le=1.0)
    alignment_method: str = ""
    explanation: str
    precedence_applied: str | None = None
    compound_group_id: str | None = None
    evidence: list[EvidenceItem] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    ambiguous_reason: str | None = None


class DeltaIntelligenceOutput(BaseModel):
    """Structured output of the Delta Intelligence specialist."""

    project_id: str
    original_doc_ids: list[str] = Field(default_factory=list)
    revised_doc_ids: list[str] = Field(default_factory=list)
    addendum_doc_ids: list[str] = Field(default_factory=list)
    extracted_original_count: int = 0
    extracted_revised_count: int = 0
    changes: list[RequirementChange] = Field(default_factory=list)
    summary: dict[str, int] = Field(default_factory=dict)
    precedence_notes: list[str] = Field(default_factory=list)
    execution_metadata: dict[str, Any] = Field(default_factory=dict)
