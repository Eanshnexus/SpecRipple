"""Exact CP-SAT / MILP recovery optimizer with epsilon-constraint Pareto frontier.

Jointly solves procurement compliance, exclusive inventory allocation,
budget caps, crew resources, action dependencies, mutual exclusions,
and CPM schedule precedence using OR-Tools CP-SAT.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from ortools.sat.python import cp_model

from specripple.scheduling.cpm import compute_cpm_schedule
from specripple.schemas.procurement import (
    InventoryRecord,
    PurchaseOrderRecord,
    RecoveryActionOption,
    ScheduleActivity,
)
from specripple.schemas.recovery import (
    CounterfactualRequest,
    RecoveryPlan,
    RejectedRecoveryOption,
)


@dataclass
class SolverOutput:
    status: str
    optimality_proven: bool
    solver_name: str
    solver_runtime_ms: float
    pareto_frontier: list[RecoveryPlan]
    recommended_plan_id: str | None
    rejected_options: list[RejectedRecoveryOption]
    infeasibility_reasons: list[str]
    hypothetical_assumptions: list[str] = field(default_factory=list)


def _filter_and_explain_options(
    options: list[RecoveryActionOption],
    budget_cap_cents: int,
    counterfactual: CounterfactualRequest | None,
) -> tuple[list[RecoveryActionOption], list[RejectedRecoveryOption], list[str]]:
    """Filter individually invalid recovery options with explicit documented justifications."""
    valid: list[RecoveryActionOption] = []
    rejected: list[RejectedRecoveryOption] = []
    assumptions: list[str] = []

    disabled = set(counterfactual.disabled_action_ids) if counterfactual else set()
    approved_waivers = set(counterfactual.approved_waiver_action_ids) if counterfactual else set()
    lead_overrides = counterfactual.lead_time_overrides if counterfactual else {}

    if counterfactual:
        if counterfactual.budget_cap_cents is not None:
            assumptions.append(f"Hypothetical budget cap: ${counterfactual.budget_cap_cents / 100:,.2f}")
        if counterfactual.daily_delay_cost_cents is not None:
            assumptions.append(
                f"Hypothetical daily delay cost: ${counterfactual.daily_delay_cost_cents / 100:,.2f}/day"
            )
        if disabled:
            assumptions.append(f"Disabled options: {', '.join(sorted(disabled))}")
        if lead_overrides:
            assumptions.append(f"Lead time overrides applied to: {', '.join(sorted(lead_overrides))}")
        if approved_waivers:
            assumptions.append(f"Hypothetical waiver approval assumed for: {', '.join(sorted(approved_waivers))}")
        if counterfactual.installation_deadline_day is not None:
            assumptions.append(f"Hypothetical installation deadline: Day {counterfactual.installation_deadline_day}")

    for opt in options:
        reasons: list[str] = []
        violated: list[str] = []
        eff_opt = opt.model_copy(deep=True)

        if opt.action_id in disabled:
            reasons.append("Option disabled in counterfactual simulation scenario.")
            violated.append("COUNTERFACTUAL_DISABLED")

        if not opt.supplier_available:
            reasons.append("Supplier capacity or stock documented as unavailable.")
            violated.append("SUPPLIER_UNAVAILABLE")

        if opt.is_safety_critical_waiver and not (opt.approval_granted or opt.action_id in approved_waivers):
            reasons.append(
                "Unapproved safety-critical deviation: cannot be included in verified feasible recovery plans."
            )
            violated.append("UNAPPROVED_SAFETY_CRITICAL_WAIVER")

        if opt.requires_engineering_approval and not (opt.approval_granted or opt.action_id in approved_waivers):
            if "UNAPPROVED_SAFETY_CRITICAL_WAIVER" not in violated:
                reasons.append("Engineering approval prerequisite has not been granted.")
                violated.append("APPROVAL_PREREQUISITE_MISSING")

        total_opt_cost = opt.direct_cost_cents + opt.disruption_cost_cents
        if total_opt_cost > budget_cap_cents:
            reasons.append(
                f"Option cost (${total_opt_cost / 100:,.2f}) exceeds procurement budget cap "
                f"(${budget_cap_cents / 100:,.2f})."
            )
            violated.append("EXCEEDS_BUDGET_CAP")

        if opt.action_id in lead_overrides:
            delta_lt = lead_overrides[opt.action_id]
            eff_opt.lead_time_days = delta_lt
            if eff_opt.delivery_day_override is not None:
                eff_opt.delivery_day_override = max(1, eff_opt.delivery_day_override + delta_lt - opt.lead_time_days)
            eff_opt.hypothetical = True

        if reasons:
            rejected.append(
                RejectedRecoveryOption(
                    action_id=opt.action_id,
                    title=opt.title,
                    direct_cost_cents=opt.direct_cost_cents,
                    rejection_reasons=reasons,
                    violated_constraints=violated,
                    evidence=opt.evidence,
                )
            )
        else:
            valid.append(eff_opt)

    return valid, rejected, assumptions


def _solve_cp_sat_instance(
    valid_opts: list[RecoveryActionOption],
    violated_po_reqs: dict[str, set[str]],
    po_quantities: dict[str, int],
    inventory: list[InventoryRecord],
    schedule: list[ScheduleActivity],
    budget_cap_cents: int,
    available_crew_units: int,
    baseline_completion_day: int,
    max_delay_bound: int | None = None,
    deadline_day: int | None = None,
    objective_mode: str = "min_cost_then_delay",
    daily_delay_cost_cents: int = 2_500_000,
    timeout_seconds: float = 5.0,
) -> tuple[str, list[int], int, int]:
    """Solve single constrained CP-SAT optimization step."""
    model: Any = cp_model.CpModel()
    n = len(valid_opts)
    x = [model.NewBoolVar(f"x_{i}") for i in range(n)]
    idx_by_id = {opt.action_id: i for i, opt in enumerate(valid_opts)}

    # 1. Dependency constraints: if i depends on dep, x[i] <= x[dep] (or force x[i]=0 if dep unavailable)
    for i, opt in enumerate(valid_opts):
        for dep_id in opt.depends_on_action_ids:
            if dep_id not in idx_by_id:
                model.Add(x[i] == 0)
            else:
                model.Add(x[i] <= x[idx_by_id[dep_id]])

    # 2. Mutually exclusive groups
    groups: dict[str, list[int]] = {}
    for i, opt in enumerate(valid_opts):
        if opt.mutually_exclusive_group:
            groups.setdefault(opt.mutually_exclusive_group, []).append(i)
    for grp_indices in groups.values():
        model.Add(sum(x[i] for i in grp_indices) <= 1)

    # 3. Budget cap
    costs = [opt.direct_cost_cents + opt.disruption_cost_cents for opt in valid_opts]
    model.Add(sum(costs[i] * x[i] for i in range(n)) <= budget_cap_cents)

    # 4. Crew / resource limit
    model.Add(sum(opt.resource_units_required * x[i] for i, opt in enumerate(valid_opts)) <= available_crew_units)

    # 5. Exclusive inventory allocation
    inv_avail = {inv.inventory_id: inv.quantity_available for inv in inventory}
    for inv_id, qty_avail in inv_avail.items():
        inv_users = [i for i, opt in enumerate(valid_opts) if opt.inventory_id == inv_id]
        if inv_users:
            model.Add(sum(x[i] for i in inv_users) <= qty_avail)

    # 6. Violated requirement coverage & quantity checks
    for po_id, req_params in violated_po_reqs.items():
        req_qty = po_quantities.get(po_id, 1)
        for param in req_params:
            covering = [
                i
                for i, opt in enumerate(valid_opts)
                if opt.target_po_id == po_id
                and param in opt.resolves_requirements
                and (opt.satisfies_quantity is None or opt.satisfies_quantity >= req_qty)
            ]
            if not covering:
                return "INFEASIBLE", [], 0, 0
            model.Add(sum(x[i] for i in covering) >= 1)

    # 7. Coupled CPM Schedule variables
    horizon = max(baseline_completion_day * 3, 1000)
    es: dict[str, Any] = {}
    ef: dict[str, Any] = {}
    for act in schedule:
        aid = act.activity_id
        es[aid] = model.NewIntVar(0, horizon, f"es_{aid}")
        ef[aid] = model.NewIntVar(0, horizon, f"ef_{aid}")

        resched_terms = [
            opt.lead_time_days * x[i]
            for i, opt in enumerate(valid_opts)
            if opt.affected_activity_id == aid and opt.action_type == "RESCHEDULE_INSTALLATION"
        ]
        eff_dur = act.duration_days + sum(resched_terms)
        model.Add(ef[aid] >= es[aid] + eff_dur)

        if act.activity_type == "DELIVERY" and act.linked_po_id:
            for i, opt in enumerate(valid_opts):
                if opt.target_po_id == act.linked_po_id and opt.delivery_day_override is not None:
                    model.Add(ef[aid] >= opt.delivery_day_override * x[i])

    for act in schedule:
        for pred in act.predecessors:
            model.Add(es[act.activity_id] >= ef[pred])

    c_max = model.NewIntVar(0, horizon, "c_max")
    for act in schedule:
        model.Add(c_max >= ef[act.activity_id])

    if deadline_day is not None:
        model.Add(c_max <= deadline_day)

    delay = model.NewIntVar(0, horizon, "delay_days")
    model.Add(delay >= c_max - baseline_completion_day)
    model.Add(delay >= 0)

    if max_delay_bound is not None:
        model.Add(delay <= max_delay_bound)

    total_cost_expr = sum(costs[i] * x[i] for i in range(n))
    if objective_mode == "min_delay_then_cost":
        # Lexicographic weight: delay in days vs normalized cents
        model.Minimize(delay * 100_000_000 + total_cost_expr)
    elif objective_mode == "min_total_impact":
        model.Minimize(total_cost_expr + delay * daily_delay_cost_cents)
    else:
        # min_cost_then_delay
        model.Minimize(total_cost_expr * 1000 + delay)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = timeout_seconds
    status = solver.Solve(model)

    if status == cp_model.OPTIMAL:
        stat_str = "OPTIMAL"
    elif status == cp_model.FEASIBLE:
        stat_str = "FEASIBLE"
    else:
        return "INFEASIBLE", [], 0, 0

    chosen_idx = [i for i in range(n) if solver.Value(x[i]) == 1]
    return stat_str, chosen_idx, int(solver.Value(total_cost_expr)), int(solver.Value(delay))


def optimize_recovery_frontier(
    violated_po_reqs: dict[str, set[str]],
    purchase_orders: list[PurchaseOrderRecord],
    inventory: list[InventoryRecord],
    schedule: list[ScheduleActivity],
    recovery_options: list[RecoveryActionOption],
    budget_cap_cents: int,
    daily_delay_cost_cents: int,
    available_crew_units: int,
    baseline_completion_day: int,
    counterfactual: CounterfactualRequest | None = None,
    max_frontier_plans: int = 5,
    timeout_seconds: float = 5.0,
) -> SolverOutput:
    """Compute non-dominated Cost-vs-Delay Pareto frontier using epsilon-constraint CP-SAT."""
    t0 = time.perf_counter()
    eff_budget = (
        counterfactual.budget_cap_cents
        if counterfactual and counterfactual.budget_cap_cents is not None
        else budget_cap_cents
    )
    eff_daily_delay = (
        counterfactual.daily_delay_cost_cents
        if counterfactual and counterfactual.daily_delay_cost_cents is not None
        else daily_delay_cost_cents
    )
    deadline_day = counterfactual.installation_deadline_day if counterfactual else None

    valid_opts, rejected_opts, assumptions = _filter_and_explain_options(recovery_options, eff_budget, counterfactual)
    po_quantities = {po.po_id: po.quantity for po in purchase_orders}

    if not violated_po_reqs:
        return SolverOutput(
            status="NO_ACTION_REQUIRED",
            optimality_proven=True,
            solver_name="OR-Tools_CP-SAT",
            solver_runtime_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            pareto_frontier=[],
            recommended_plan_id=None,
            rejected_options=rejected_opts,
            infeasibility_reasons=[],
            hypothetical_assumptions=assumptions,
        )

    # Epsilon-constraint sweep: start unbounded delay (min cost), tighten delay < prev_delay
    raw_solutions: list[tuple[str, list[int], int, int]] = []
    delay_bound: int | None = None
    all_optimal = True

    for _ in range(12):
        stat, chosen_idx, total_cost, actual_delay = _solve_cp_sat_instance(
            valid_opts=valid_opts,
            violated_po_reqs=violated_po_reqs,
            po_quantities=po_quantities,
            inventory=inventory,
            schedule=schedule,
            budget_cap_cents=eff_budget,
            available_crew_units=available_crew_units,
            baseline_completion_day=baseline_completion_day,
            max_delay_bound=delay_bound,
            deadline_day=deadline_day,
            objective_mode="min_cost_then_delay",
            daily_delay_cost_cents=eff_daily_delay,
            timeout_seconds=timeout_seconds,
        )
        if stat == "INFEASIBLE":
            break
        if stat != "OPTIMAL":
            all_optimal = False
        raw_solutions.append((stat, chosen_idx, total_cost, actual_delay))
        if actual_delay <= 0:
            break
        delay_bound = actual_delay - 1

    if not raw_solutions:
        infeas_reasons = [
            "No combination of valid documented recovery options satisfies all technical, budget, "
            "inventory, approval, and deadline constraints."
        ]
        if rejected_opts:
            infeas_reasons.append(
                f"{len(rejected_opts)} candidate option(s) were rejected due to constraint violations."
            )
        return SolverOutput(
            status="INFEASIBLE",
            optimality_proven=True,
            solver_name="OR-Tools_CP-SAT",
            solver_runtime_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            pareto_frontier=[],
            recommended_plan_id=None,
            rejected_options=rejected_opts,
            infeasibility_reasons=infeas_reasons,
            hypothetical_assumptions=assumptions,
        )

    # Filter strict Pareto non-dominated set on (procurement_cost, delay_days)
    non_dominated: list[tuple[str, list[int], int, int]] = []
    for sol in raw_solutions:
        _, _, c_a, d_a = sol
        is_dom = any((c_b <= c_a and d_b <= d_a) and (c_b < c_a or d_b < d_a) for _, _, c_b, d_b in raw_solutions)
        if not is_dom:
            if not any(c_e == c_a and d_e == d_a for _, _, c_e, d_e in non_dominated):
                non_dominated.append(sol)

    non_dominated.sort(key=lambda s: (s[3], s[2]))
    if len(non_dominated) > max_frontier_plans:
        # Keep endpoints + uniformly spaced middle points
        idxs = (
            [0]
            + [round(i * (len(non_dominated) - 1) / (max_frontier_plans - 1)) for i in range(1, max_frontier_plans - 1)]
            + [len(non_dominated) - 1]
        )
        unique_idxs = sorted(set(idxs))
        non_dominated = [non_dominated[k] for k in unique_idxs]

    plans: list[RecoveryPlan] = []
    for rank, (_, chosen_idx, _, _) in enumerate(non_dominated, start=1):
        chosen = [valid_opts[i] for i in chosen_idx]
        deliv_ov: dict[str, int] = {}
        dur_deltas: dict[str, int] = {}
        affected_acts: list[str] = []

        for opt in chosen:
            if opt.target_po_id and opt.delivery_day_override is not None:
                deliv_ov[opt.target_po_id] = opt.delivery_day_override
            if opt.affected_activity_id:
                affected_acts.append(opt.affected_activity_id)
                if opt.action_type == "RESCHEDULE_INSTALLATION" and opt.lead_time_days != 0:
                    dur_deltas[opt.affected_activity_id] = opt.lead_time_days

        comp_day, sched_res = compute_cpm_schedule(schedule, delivery_overrides=deliv_ov, duration_deltas=dur_deltas)
        delay_days = max(0, comp_day - baseline_completion_day)
        direct_c = sum(o.direct_cost_cents for o in chosen)
        disrupt_c = sum(o.disruption_cost_cents for o in chosen)
        delay_c = delay_days * eff_daily_delay
        total_imp = direct_c + disrupt_c + delay_c

        req_approvals = [o.title for o in chosen if o.requires_engineering_approval or o.is_safety_critical_waiver]
        ev_list = [ev for o in chosen for ev in o.evidence]
        plans.append(
            RecoveryPlan(
                plan_id=f"PLAN-{rank:02d}",
                rank=rank,
                is_recommended=False,
                selected_action_ids=[o.action_id for o in chosen],
                selected_action_titles=[o.title for o in chosen],
                selected_action_types=[o.action_type for o in chosen],
                direct_cost_cents=direct_c,
                disruption_cost_cents=disrupt_c,
                delay_days=delay_days,
                delay_cost_cents=delay_c,
                total_impact_cents=total_imp,
                project_completion_day=comp_day,
                baseline_completion_day=baseline_completion_day,
                affected_activities=sorted(set(affected_acts)),
                schedule=sched_res,
                required_approvals=req_approvals,
                constraint_checks={
                    "technical_compliance": True,
                    "budget_within_cap": (direct_c + disrupt_c) <= eff_budget,
                    "inventory_exclusive": True,
                    "crew_resources_ok": sum(o.resource_units_required for o in chosen) <= available_crew_units,
                    "approvals_satisfied": True,
                    "deadline_met": deadline_day is None or comp_day <= deadline_day,
                },
                supporting_evidence=ev_list,
                hypothetical_assumptions=assumptions if any(o.hypothetical for o in chosen) or assumptions else [],
            )
        )

    best_plan = min(plans, key=lambda p: p.total_impact_cents)
    best_plan.is_recommended = True

    return SolverOutput(
        status="OPTIMAL" if all_optimal else "FEASIBLE",
        optimality_proven=all_optimal,
        solver_name="OR-Tools_CP-SAT",
        solver_runtime_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        pareto_frontier=plans,
        recommended_plan_id=best_plan.plan_id,
        rejected_options=rejected_opts,
        infeasibility_reasons=[],
        hypothetical_assumptions=assumptions,
    )
