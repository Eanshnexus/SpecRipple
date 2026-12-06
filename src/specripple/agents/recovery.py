"""Recovery Intelligence specialist agent."""

from __future__ import annotations

import time
from typing import Any

from specripple.optimization.solver import optimize_recovery_frontier
from specripple.scheduling.cpm import compute_cpm_schedule
from specripple.schemas.impact import ImpactIntelligenceOutput
from specripple.schemas.procurement import ProjectBundle
from specripple.schemas.recovery import CounterfactualRequest, RecoveryIntelligenceOutput


def run_recovery_intelligence(
    bundle: ProjectBundle,
    impact_output: ImpactIntelligenceOutput,
    counterfactual: CounterfactualRequest | None = None,
    timeout_seconds: float = 5.0,
) -> RecoveryIntelligenceOutput:
    """Compute constraint-verified Pareto recovery plans from Impact Intelligence output."""
    t0 = time.perf_counter()

    # Identify violated POs & required parameters from Impact output
    violated_po_reqs: dict[str, set[str]] = {}
    unresolved_blockers: list[str] = []

    for ev in impact_output.evaluations:
        # Derive parameter name cleanly from RFI or requirement/finding trace
        if ev.compliance_state == "VIOLATED" and ev.po_id:
            param = _extract_param_from_eval(ev)
            violated_po_reqs.setdefault(ev.po_id, set()).add(param)
        elif ev.compliance_state == "UNRESOLVED" and ev.po_id:
            unresolved_blockers.append(f"{ev.po_id} ({ev.equipment_id}): unresolved compliance pending RFI.")

    baseline_day, baseline_sched = compute_cpm_schedule(bundle.schedule)

    # Check if there are NO violated commitments and only unresolved blockers
    if not violated_po_reqs and unresolved_blockers:
        return RecoveryIntelligenceOutput(
            project_id=bundle.project_id,
            status="UNRESOLVED_BLOCKED",
            readiness_status="BLOCKED_BY_UNRESOLVED",
            partial_recovery=False,
            optimality_proven=False,
            solver_name="OR-Tools_CP-SAT",
            solver_runtime_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            baseline_completion_day=baseline_day,
            baseline_schedule=baseline_sched,
            no_intervention_completion_day=impact_output.schedule_impact.unmitigated_completion_day,
            no_intervention_delay_days=impact_output.schedule_impact.unmitigated_delay_days,
            no_intervention_feasible=False,
            pareto_frontier=[],
            recommended_plan_id=None,
            rejected_options=[],
            unresolved_blockers=unresolved_blockers,
            infeasibility_reasons=[],
            assumptions={
                "budget_cap_cents": bundle.budget_cap_cents,
                "daily_delay_cost_cents": bundle.daily_delay_cost_cents,
            },
            execution_metadata={
                "agent": "Recovery Intelligence",
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            },
        )

    solver_out = optimize_recovery_frontier(
        violated_po_reqs=violated_po_reqs,
        purchase_orders=bundle.purchase_orders,
        inventory=bundle.inventory,
        schedule=bundle.schedule,
        recovery_options=bundle.recovery_options,
        budget_cap_cents=bundle.budget_cap_cents,
        daily_delay_cost_cents=bundle.daily_delay_cost_cents,
        available_crew_units=bundle.available_crew_units,
        baseline_completion_day=baseline_day,
        counterfactual=counterfactual,
        timeout_seconds=timeout_seconds,
    )

    eff_budget = (
        counterfactual.budget_cap_cents
        if counterfactual and counterfactual.budget_cap_cents is not None
        else bundle.budget_cap_cents
    )
    eff_delay = (
        counterfactual.daily_delay_cost_cents
        if counterfactual and counterfactual.daily_delay_cost_cents is not None
        else bundle.daily_delay_cost_cents
    )

    has_unresolved = len(unresolved_blockers) > 0
    if solver_out.status == "INFEASIBLE":
        readiness = "INFEASIBLE"
        is_partial = False
    elif solver_out.status == "NO_ACTION_REQUIRED":
        readiness = "BLOCKED_BY_UNRESOLVED" if has_unresolved else "NO_ACTION_REQUIRED"
        is_partial = has_unresolved
    elif has_unresolved:
        readiness = "CONDITIONAL_PARTIAL_RECOVERY"
        is_partial = True
    else:
        readiness = "FULL_RECOVERY_READY"
        is_partial = False

    return RecoveryIntelligenceOutput(
        project_id=bundle.project_id,
        status=solver_out.status,  # type: ignore[arg-type]
        readiness_status=readiness,  # type: ignore[arg-type]
        partial_recovery=is_partial,
        optimality_proven=solver_out.optimality_proven,
        solver_name=solver_out.solver_name,
        solver_runtime_ms=solver_out.solver_runtime_ms,
        baseline_completion_day=baseline_day,
        baseline_schedule=baseline_sched,
        no_intervention_completion_day=impact_output.schedule_impact.unmitigated_completion_day,
        no_intervention_delay_days=impact_output.schedule_impact.unmitigated_delay_days,
        no_intervention_feasible=(len(violated_po_reqs) == 0),
        pareto_frontier=solver_out.pareto_frontier,
        recommended_plan_id=solver_out.recommended_plan_id,
        rejected_options=solver_out.rejected_options,
        unresolved_blockers=unresolved_blockers,
        infeasibility_reasons=solver_out.infeasibility_reasons,
        assumptions={
            "budget_cap_cents": eff_budget,
            "daily_delay_cost_cents": eff_delay,
            "available_crew_units": bundle.available_crew_units,
            "hypothetical_assumptions": solver_out.hypothetical_assumptions,
            "simulated": counterfactual is not None,
        },
        execution_metadata={
            "agent": "Recovery Intelligence",
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        },
    )


def _extract_param_from_eval(ev: Any) -> str:
    if ev.finding.escalation and ev.finding.escalation.rfi_draft:
        return str(ev.finding.escalation.rfi_draft.missing_parameter)
    for line in ev.finding.reasoning_trace:
        # Match quoted parameter name in trace
        import re

        m = re.search(r"'([a-z0-9_]+)'", line)
        if m:
            return m.group(1)
    # Fallback: match against evidence quote
    if ev.finding.evidence:
        from specripple.extraction.spec_parser import _identify_parameter

        p, _, _ = _identify_parameter(ev.finding.evidence[0].quote)
        if p != "unknown_parameter":
            return p
    return "unknown_parameter"
