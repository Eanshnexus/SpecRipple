"""Impact Intelligence and Dependency Graph schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from specripple.schemas.evidence import EvidenceItem, FindingContract, RfiDraft


class GraphNode(BaseModel):
    """Typed node in the procurement dependency ripple graph."""

    node_id: str
    node_type: Literal[
        "SPECIFICATION",
        "REQUIREMENT",
        "EQUIPMENT",
        "PURCHASE_ORDER",
        "APPROVAL",
        "INVENTORY",
        "DELIVERY",
        "INSTALLATION",
        "MILESTONE",
    ]
    label: str
    status: Literal["SATISFIED", "VIOLATED", "UNRESOLVED", "UNAFFECTED", "REVALIDATION", "DELAYED"] = "UNAFFECTED"
    metadata: dict[str, Any] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    """Typed evidence-backed edge in the procurement dependency graph."""

    edge_id: str
    source: str
    target: str
    edge_type: Literal[
        "REQUIREMENT_APPLIES_TO",
        "DOCUMENT_DESCRIBES",
        "PURCHASE_ORDER_CONTAINS",
        "SUBMITTAL_APPROVES",
        "EQUIPMENT_REQUIRED_BY",
        "ACTIVITY_DEPENDS_ON",
        "INVENTORY_ALLOCATED_TO",
        "REVISION_SUPERSEDES",
    ]
    status: Literal["SATISFIED", "VIOLATED", "UNRESOLVED", "UNAFFECTED"] = "UNAFFECTED"
    origin: str = "project_data"
    evidence: list[EvidenceItem] = Field(default_factory=list)


class RequirementCommitmentEvaluation(BaseModel):
    """3-state evaluation of a single requirement against a single commitment/equipment."""

    eval_id: str
    requirement_id: str
    change_id: str | None = None
    equipment_id: str
    po_id: str | None = None
    submittal_id: str | None = None
    compliance_state: Literal["SATISFIED", "VIOLATED", "UNRESOLVED"]
    # Separate operational consequence metadata
    affected: bool
    revalidation_required: bool = False
    procurement_amendment_required: bool = False
    schedule_risk: bool = False
    human_review_required: bool = False
    evidence_conflict: bool = False
    conflict_details: str | None = None
    observed_value: float | str | bool | None = None
    observed_unit: str | None = None
    required_value: float | str | bool | None = None
    required_unit: str | None = None
    confidence_features: dict[str, float] = Field(default_factory=dict)
    finding: FindingContract


class ScheduleImpactSummary(BaseModel):
    """Impact on schedule activities and project completion prior to recovery."""

    baseline_completion_day: int
    unmitigated_completion_day: int | None = None
    unmitigated_delay_days: int | None = None
    affected_activities: list[str] = Field(default_factory=list)
    critical_path_activities: list[str] = Field(default_factory=list)
    float_absorbed_activities: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class ImpactIntelligenceOutput(BaseModel):
    """Structured output of the Impact Intelligence specialist."""

    project_id: str
    evaluations: list[RequirementCommitmentEvaluation] = Field(default_factory=list)
    graph_nodes: list[GraphNode] = Field(default_factory=list)
    graph_edges: list[GraphEdge] = Field(default_factory=list)
    rfi_drafts: list[RfiDraft] = Field(default_factory=list)
    schedule_impact: ScheduleImpactSummary
    summary: dict[str, int] = Field(default_factory=dict)
    execution_metadata: dict[str, Any] = Field(default_factory=dict)
