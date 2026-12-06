"""Recovery Intelligence, Scheduling, and Counterfactual Simulation schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from specripple.schemas.evidence import EvidenceItem


class ScheduleActivityResult(BaseModel):
    """Calculated CPM schedule values for a single activity."""

    activity_id: str
    name: str
    activity_type: str
    duration_days: int
    early_start: int
    early_finish: int
    late_start: int
    late_finish: int
    total_float: int
    is_critical: bool
    linked_po_id: str | None = None


class RejectedRecoveryOption(BaseModel):
    """Documented reason why a candidate recovery option was rejected."""

    action_id: str
    title: str
    direct_cost_cents: int
    rejection_reasons: list[str]
    violated_constraints: list[str]
    evidence: list[EvidenceItem] = Field(default_factory=list)


class RecoveryPlan(BaseModel):
    """A single constraint-verified, non-dominated recovery plan."""

    plan_id: str
    rank: int = 1
    is_recommended: bool = False
    selected_action_ids: list[str] = Field(default_factory=list)
    selected_action_titles: list[str] = Field(default_factory=list)
    selected_action_types: list[str] = Field(default_factory=list)
    direct_cost_cents: int
    disruption_cost_cents: int
    delay_days: int
    delay_cost_cents: int
    total_impact_cents: int
    project_completion_day: int
    baseline_completion_day: int
    affected_activities: list[str] = Field(default_factory=list)
    schedule: list[ScheduleActivityResult] = Field(default_factory=list)
    required_approvals: list[str] = Field(default_factory=list)
    constraint_checks: dict[str, bool] = Field(default_factory=dict)
    supporting_evidence: list[EvidenceItem] = Field(default_factory=list)
    hypothetical_assumptions: list[str] = Field(default_factory=list)


class RecoveryIntelligenceOutput(BaseModel):
    """Structured output of the Recovery Intelligence specialist."""

    project_id: str
    status: Literal["OPTIMAL", "FEASIBLE", "INFEASIBLE", "NO_ACTION_REQUIRED", "UNRESOLVED_BLOCKED"]
    readiness_status: Literal[
        "FULL_RECOVERY_READY",
        "CONDITIONAL_PARTIAL_RECOVERY",
        "BLOCKED_BY_UNRESOLVED",
        "INFEASIBLE",
        "NO_ACTION_REQUIRED",
    ] = "FULL_RECOVERY_READY"
    partial_recovery: bool = False
    optimality_proven: bool = False
    solver_name: str = "PuLP_CBC"
    solver_runtime_ms: float = 0.0
    baseline_completion_day: int
    baseline_schedule: list[ScheduleActivityResult] = Field(default_factory=list)
    no_intervention_completion_day: int | None = None
    no_intervention_delay_days: int | None = None
    no_intervention_feasible: bool = False
    pareto_frontier: list[RecoveryPlan] = Field(default_factory=list)
    recommended_plan_id: str | None = None
    rejected_options: list[RejectedRecoveryOption] = Field(default_factory=list)
    unresolved_blockers: list[str] = Field(default_factory=list)
    infeasibility_reasons: list[str] = Field(default_factory=list)
    assumptions: dict[str, Any] = Field(default_factory=dict)
    execution_metadata: dict[str, Any] = Field(default_factory=dict)


class CounterfactualRequest(BaseModel):
    """Hypothetical scenario parameters for counterfactual recovery re-optimization."""

    project_id: str
    daily_delay_cost_cents: int | None = Field(default=None, ge=0)
    budget_cap_cents: int | None = Field(default=None, ge=0)
    disabled_action_ids: list[str] = Field(default_factory=list)
    lead_time_overrides: dict[str, int] = Field(default_factory=dict)
    approved_waiver_action_ids: list[str] = Field(default_factory=list)
    installation_deadline_day: int | None = Field(default=None, ge=1)
