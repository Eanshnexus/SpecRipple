"""Independently constructed multi-PO Optimization Challenge Suite.

Generates difficult coupled recovery problems (shared limited inventory,
tight crew resources, budget caps, multiple critical-path branches,
mutually exclusive actions, dependencies, and invalid low-cost waivers)
and compares 5 solvers:
1. greedy_cheapest
2. greedy_min_delay
3. coordinated_heuristic
4. specripple_cpsat
5. brute_force_optimum (independent exhaustive verifier)
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass
from typing import Any

import numpy as np

from specripple.optimization.solver import optimize_recovery_frontier
from specripple.scheduling.cpm import compute_cpm_schedule
from specripple.schemas.procurement import (
    InventoryRecord,
    PurchaseOrderRecord,
    RecoveryActionOption,
    ScheduleActivity,
)


@dataclass
class OptChallengeCase:
    case_id: str
    violated_po_reqs: dict[str, set[str]]
    purchase_orders: list[PurchaseOrderRecord]
    inventory: list[InventoryRecord]
    schedule: list[ScheduleActivity]
    options: list[RecoveryActionOption]
    budget_cap_cents: int
    daily_delay_cost_cents: int
    available_crew_units: int
    baseline_completion_day: int


def generate_opt_challenge_cases(n_cases: int = 25, base_seed: int = 60_000) -> list[OptChallengeCase]:
    """Generate diverse multi-PO contention optimization challenges."""
    cases: list[OptChallengeCase] = []
    for i in range(n_cases):
        rng = random.Random(base_seed + i)
        daily_delay = rng.choice([2_000_000, 3_000_000, 4_000_000])
        base_comp = 100

        pos = [
            PurchaseOrderRecord(
                po_id="PO-A",
                po_number="PO-CH-A",
                supplier="Synth A",
                equipment_id="EQ-A",
                equipment_category="switchgear",
                quantity=1,
                unit_cost_cents=8_000_000,
                total_cost_cents=8_000_000,
                committed_delivery_day=45,
                status="IN_MANUFACTURING",
            ),
            PurchaseOrderRecord(
                po_id="PO-B",
                po_number="PO-CH-B",
                supplier="Synth B",
                equipment_id="EQ-B",
                equipment_category="switchgear",
                quantity=1,
                unit_cost_cents=8_000_000,
                total_cost_cents=8_000_000,
                committed_delivery_day=45,
                status="IN_MANUFACTURING",
            ),
            PurchaseOrderRecord(
                po_id="PO-C",
                po_number="PO-CH-C",
                supplier="Synth C",
                equipment_id="EQ-C",
                equipment_category="circuit_breakers",
                quantity=1,
                unit_cost_cents=4_000_000,
                total_cost_cents=4_000_000,
                committed_delivery_day=30,
                status="IN_MANUFACTURING",
            ),
        ]
        # Shared single unit of inventory!
        inv = [
            InventoryRecord(
                inventory_id="INV-SHARED",
                equipment_id="EQ-STD",
                equipment_category="switchgear",
                quantity_available=1,
                location="Central Yard",
                unit_value_cents=6_000_000,
                delivery_days=4,
            )
        ]
        # Two parallel critical/near-critical branches (A and B) + float branch (C)
        sched = [
            ScheduleActivity(
                activity_id="DEL-A",
                name="Deliver PO-A",
                activity_type="DELIVERY",
                duration_days=45,
                predecessors=[],
                linked_po_id="PO-A",
            ),
            ScheduleActivity(
                activity_id="INS-A",
                name="Install PO-A",
                activity_type="INSTALLATION",
                duration_days=35,
                predecessors=["DEL-A"],
                linked_po_id="PO-A",
            ),
            ScheduleActivity(
                activity_id="DEL-B",
                name="Deliver PO-B",
                activity_type="DELIVERY",
                duration_days=45,
                predecessors=[],
                linked_po_id="PO-B",
            ),
            ScheduleActivity(
                activity_id="INS-B",
                name="Install PO-B",
                activity_type="INSTALLATION",
                duration_days=35,
                predecessors=["DEL-B"],
                linked_po_id="PO-B",
            ),
            ScheduleActivity(
                activity_id="DEL-C",
                name="Deliver PO-C",
                activity_type="DELIVERY",
                duration_days=30,
                predecessors=[],
                linked_po_id="PO-C",
            ),
            ScheduleActivity(
                activity_id="COMM",
                name="Commission",
                activity_type="COMMISSIONING",
                duration_days=20,
                predecessors=["INS-A", "INS-B", "DEL-C"],
                is_milestone=True,
            ),
        ]

        # Construct deliberate greedy contention:
        # Both PO-A and PO-B have a cheap INV-SHARED option, plus upgrade/expedite options.
        # On PO-A, upgrade has huge delay (+20d) unless paired or expedited; on PO-B, upgrade is moderate (+8d).
        # Greedy cheapest tries INV-SHARED for BOTH PO-A and PO-B -> violates exclusive inventory!
        a_inv_cost = rng.randint(4_000_000, 6_000_000)
        b_inv_cost = a_inv_cost + rng.randint(500_000, 1_500_000)
        a_upg_cost = rng.randint(10_000_000, 13_000_000)
        b_upg_cost = rng.randint(11_000_000, 14_000_000)
        a_exp_cost = rng.randint(17_000_000, 21_000_000)
        b_exp_cost = rng.randint(18_000_000, 22_000_000)
        c_upg_cost = rng.randint(3_000_000, 5_000_000)

        options = [
            # Invalid safety waiver (cheapest trap)
            RecoveryActionOption(
                action_id="OPT-WAIVER-A",
                action_type="REQUEST_ENGINEERING_APPROVAL",
                title="Unapproved safety waiver PO-A",
                target_po_id="PO-A",
                direct_cost_cents=500_000,
                is_safety_critical_waiver=True,
                requires_engineering_approval=True,
                approval_granted=False,
                resolves_requirements=["short_circuit_current_rating"],
            ),
            # PO-A options (shared INV vs heavy-delay upgrade vs fast expedite)
            RecoveryActionOption(
                action_id="OPT-A-INV",
                action_type="REALLOCATE_INVENTORY",
                title="Allocate Shared Yard Unit to PO-A",
                target_po_id="PO-A",
                inventory_id="INV-SHARED",
                affected_activity_id="DEL-A",
                direct_cost_cents=a_inv_cost,
                delivery_day_override=50,
                resolves_requirements=["short_circuit_current_rating"],
                mutually_exclusive_group="GRP-A",
                resource_units_required=2,
            ),
            RecoveryActionOption(
                action_id="OPT-A-UPG",
                action_type="UPGRADE_EQUIPMENT",
                title="Factory Upgrade PO-A (+20d)",
                target_po_id="PO-A",
                affected_activity_id="DEL-A",
                direct_cost_cents=a_upg_cost,
                delivery_day_override=65,
                resolves_requirements=["short_circuit_current_rating"],
                mutually_exclusive_group="GRP-A",
                resource_units_required=4,
            ),
            RecoveryActionOption(
                action_id="OPT-A-EXP",
                action_type="EXPEDITE_DELIVERY",
                title="Air-Freight Alt PO-A (+3d)",
                target_po_id="PO-A",
                affected_activity_id="DEL-A",
                direct_cost_cents=a_exp_cost,
                delivery_day_override=48,
                resolves_requirements=["short_circuit_current_rating"],
                mutually_exclusive_group="GRP-A",
                resource_units_required=2,
            ),
            # PO-B options
            RecoveryActionOption(
                action_id="OPT-B-INV",
                action_type="REALLOCATE_INVENTORY",
                title="Allocate Shared Yard Unit to PO-B",
                target_po_id="PO-B",
                inventory_id="INV-SHARED",
                affected_activity_id="DEL-B",
                direct_cost_cents=b_inv_cost,
                delivery_day_override=51,
                resolves_requirements=["short_circuit_current_rating"],
                mutually_exclusive_group="GRP-B",
                resource_units_required=2,
            ),
            RecoveryActionOption(
                action_id="OPT-B-UPG",
                action_type="UPGRADE_EQUIPMENT",
                title="Factory Upgrade PO-B (+8d)",
                target_po_id="PO-B",
                affected_activity_id="DEL-B",
                direct_cost_cents=b_upg_cost,
                delivery_day_override=53,
                resolves_requirements=["short_circuit_current_rating"],
                mutually_exclusive_group="GRP-B",
                resource_units_required=3,
            ),
            RecoveryActionOption(
                action_id="OPT-B-EXP",
                action_type="EXPEDITE_DELIVERY",
                title="Air-Freight Alt PO-B (+2d)",
                target_po_id="PO-B",
                affected_activity_id="DEL-B",
                direct_cost_cents=b_exp_cost,
                delivery_day_override=47,
                resolves_requirements=["short_circuit_current_rating"],
                mutually_exclusive_group="GRP-B",
                resource_units_required=2,
            ),
            # PO-C (off critical path, 15d float! Cheap slow option is absorbed by float)
            RecoveryActionOption(
                action_id="OPT-C-SLOW",
                action_type="AMEND_PO",
                title="Standard Lead Breaker Amendment PO-C (+12d in float)",
                target_po_id="PO-C",
                affected_activity_id="DEL-C",
                direct_cost_cents=c_upg_cost,
                delivery_day_override=42,
                resolves_requirements=["interrupting_rating"],
                mutually_exclusive_group="GRP-C",
                resource_units_required=1,
            ),
            RecoveryActionOption(
                action_id="OPT-C-FAST",
                action_type="EXPEDITE_DELIVERY",
                title="Expedited Breaker PO-C (+0d)",
                target_po_id="PO-C",
                affected_activity_id="DEL-C",
                direct_cost_cents=c_upg_cost + 4_500_000,
                delivery_day_override=30,
                resolves_requirements=["interrupting_rating"],
                mutually_exclusive_group="GRP-C",
                resource_units_required=1,
            ),
            # Dependent installation acceleration for PO-A upgrade
            RecoveryActionOption(
                action_id="OPT-A-CREW",
                action_type="RESCHEDULE_INSTALLATION",
                title="Double-Shift Install PO-A (-6d)",
                target_po_id="PO-A",
                affected_activity_id="INS-A",
                direct_cost_cents=0,
                disruption_cost_cents=2_200_000,
                lead_time_days=-6,
                depends_on_action_ids=["OPT-A-UPG"],
                resource_units_required=2,
            ),
        ]

        violated = {
            "PO-A": {"short_circuit_current_rating"},
            "PO-B": {"short_circuit_current_rating"},
            "PO-C": {"interrupting_rating"},
        }
        # Budget & crew tight enough that min-delay greedy or uncoordinated greedy fails constraints!
        budget_cap = a_inv_cost + b_upg_cost + c_upg_cost + 6_000_000
        crew_limit = 7

        cases.append(
            OptChallengeCase(
                case_id=f"OPT-CH-{i + 1:02d}",
                violated_po_reqs=violated,
                purchase_orders=pos,
                inventory=inv,
                schedule=sched,
                options=options,
                budget_cap_cents=budget_cap,
                daily_delay_cost_cents=daily_delay,
                available_crew_units=crew_limit,
                baseline_completion_day=base_comp,
            )
        )
    return cases


def _check_plan_valid(
    chosen: list[RecoveryActionOption],
    case: OptChallengeCase,
) -> tuple[bool, int, int, int]:
    """Validate all hard constraints independently and return (valid, cost, delay, impact)."""
    chosen_ids = {o.action_id for o in chosen}
    if any(not o.supplier_available for o in chosen):
        return False, 0, 0, 0
    if any((o.is_safety_critical_waiver or o.requires_engineering_approval) and not o.approval_granted for o in chosen):
        return False, 0, 0, 0
    if any(dep not in chosen_ids for o in chosen for dep in o.depends_on_action_ids):
        return False, 0, 0, 0
    groups = [o.mutually_exclusive_group for o in chosen if o.mutually_exclusive_group]
    if len(groups) != len(set(groups)):
        return False, 0, 0, 0
    if sum(o.resource_units_required for o in chosen) > case.available_crew_units:
        return False, 0, 0, 0

    inv_avail = {inv.inventory_id: inv.quantity_available for inv in case.inventory}
    inv_used: dict[str, int] = {}
    for o in chosen:
        if o.inventory_id:
            inv_used[o.inventory_id] = inv_used.get(o.inventory_id, 0) + 1
            if inv_used[o.inventory_id] > inv_avail.get(o.inventory_id, 0):
                return False, 0, 0, 0

    cost = sum(o.direct_cost_cents + o.disruption_cost_cents for o in chosen)
    if cost > case.budget_cap_cents:
        return False, 0, 0, 0

    covered: dict[str, set[str]] = {po_id: set() for po_id in case.violated_po_reqs}
    deliv_ov: dict[str, int] = {}
    dur_deltas: dict[str, int] = {}
    for o in chosen:
        if o.target_po_id and o.target_po_id in covered:
            covered[o.target_po_id].update(o.resolves_requirements)
        if o.target_po_id and o.delivery_day_override is not None:
            deliv_ov[o.target_po_id] = o.delivery_day_override
        if o.affected_activity_id and o.action_type == "RESCHEDULE_INSTALLATION":
            dur_deltas[o.affected_activity_id] = o.lead_time_days

    if any(not reqs.issubset(covered[po_id]) for po_id, reqs in case.violated_po_reqs.items()):
        return False, 0, 0, 0

    comp_day, _ = compute_cpm_schedule(case.schedule, delivery_overrides=deliv_ov, duration_deltas=dur_deltas)
    delay = max(0, comp_day - case.baseline_completion_day)
    impact = cost + delay * case.daily_delay_cost_cents
    return True, cost, delay, impact


def _brute_force_opt(case: OptChallengeCase) -> tuple[int, int, int]:
    """Independent exhaustive reference optimum returning (best_impact, best_cost, best_delay)."""
    n = len(case.options)
    best: tuple[int, int, int] | None = None
    for mask in range(1, 1 << n):
        chosen = [case.options[i] for i in range(n) if (mask >> i) & 1]
        ok, cost, delay, imp = _check_plan_valid(chosen, case)
        if ok and (best is None or imp < best[0]):
            best = (imp, cost, delay)
    assert best is not None, f"Challenge case {case.case_id} should be feasible."
    return best


def _run_greedy_mode(case: OptChallengeCase, mode: str) -> tuple[bool, int, int, int]:
    """Run greedy_cheapest, greedy_min_delay, or coordinated_heuristic."""
    rem_budget = case.budget_cap_cents
    rem_crew = case.available_crew_units
    rem_inv = {inv.inventory_id: inv.quantity_available for inv in case.inventory}
    chosen: list[RecoveryActionOption] = []

    for po_id in sorted(case.violated_po_reqs):
        cands = [
            o
            for o in case.options
            if o.target_po_id == po_id
            and o.resolves_requirements
            and o.supplier_available
            and not ((o.is_safety_critical_waiver or o.requires_engineering_approval) and not o.approval_granted)
        ]
        if mode == "coordinated_heuristic":
            # Filter by remaining global resources + rank by estimated total impact
            cands = [
                o
                for o in cands
                if (o.direct_cost_cents + o.disruption_cost_cents) <= rem_budget
                and o.resource_units_required <= rem_crew
                and (not o.inventory_id or rem_inv.get(o.inventory_id, 0) >= 1)
            ]
        if not cands:
            return False, 0, 0, 0

        if mode == "greedy_min_delay":
            pick = min(cands, key=lambda o: (o.delivery_day_override or 999, o.direct_cost_cents))
        elif mode == "coordinated_heuristic":
            pick = min(
                cands,
                key=lambda o: (
                    (o.direct_cost_cents + o.disruption_cost_cents)
                    + max(0, (o.delivery_day_override or 45) - 45) * case.daily_delay_cost_cents
                ),
            )
            rem_budget -= pick.direct_cost_cents + pick.disruption_cost_cents
            rem_crew -= pick.resource_units_required
            if pick.inventory_id:
                rem_inv[pick.inventory_id] -= 1
        else:
            # greedy_cheapest
            pick = min(cands, key=lambda o: o.direct_cost_cents + o.disruption_cost_cents)
        chosen.append(pick)

    return _check_plan_valid(chosen, case)


def evaluate_optimization_challenge(n_cases: int = 25) -> dict[str, Any]:
    """Run all 5 solvers across the multi-PO contention challenge suite."""
    cases = generate_opt_challenge_cases(n_cases=n_cases)
    bf_optima = [_brute_force_opt(c) for c in cases]

    methods = ["greedy_cheapest", "greedy_min_delay", "coordinated_heuristic", "specripple_cpsat"]
    summary: dict[str, Any] = {
        "n_cases": len(cases),
        "brute_force_mean_impact_cents": round(float(np.mean([x[0] for x in bf_optima])), 2),
        "solvers": [],
    }

    for m in methods:
        feas = 0
        viol = 0
        costs: list[int] = []
        delays: list[int] = []
        impacts: list[int] = []
        gaps: list[float] = []
        times_ms: list[float] = []

        for case, (gt_imp, _, _) in zip(cases, bf_optima):
            t0 = time.perf_counter()
            if m == "specripple_cpsat":
                out = optimize_recovery_frontier(
                    violated_po_reqs=case.violated_po_reqs,
                    purchase_orders=case.purchase_orders,
                    inventory=case.inventory,
                    schedule=case.schedule,
                    recovery_options=case.options,
                    budget_cap_cents=case.budget_cap_cents,
                    daily_delay_cost_cents=case.daily_delay_cost_cents,
                    available_crew_units=case.available_crew_units,
                    baseline_completion_day=case.baseline_completion_day,
                )
                dt = (time.perf_counter() - t0) * 1000.0
                times_ms.append(dt)
                if out.pareto_frontier:
                    rec = next((p for p in out.pareto_frontier if p.is_recommended), out.pareto_frontier[0])
                    chosen = [o for o in case.options if o.action_id in set(rec.selected_action_ids)]
                    ok, c_val, d_val, i_val = _check_plan_valid(chosen, case)
                else:
                    ok, c_val, d_val, i_val = False, 0, 0, 0
            else:
                ok, c_val, d_val, i_val = _run_greedy_mode(case, m)
                dt = (time.perf_counter() - t0) * 1000.0
                times_ms.append(dt)

            if ok:
                feas += 1
                costs.append(c_val)
                delays.append(d_val)
                impacts.append(i_val)
                gaps.append(max(0.0, (i_val - gt_imp) / max(1, gt_imp) * 100.0))
            else:
                viol += 1

        summary["solvers"].append(
            {
                "name": m,
                "feasibility_rate": round(feas / len(cases), 4),
                "constraint_violation_rate": round(viol / len(cases), 4),
                "mean_direct_cost_cents": round(float(np.mean(costs)), 2) if costs else None,
                "mean_delay_days": round(float(np.mean(delays)), 2) if delays else None,
                "mean_total_impact_cents": round(float(np.mean(impacts)), 2) if impacts else None,
                "mean_optimality_gap_pct": round(float(np.mean(gaps)), 4) if gaps else None,
                "mean_runtime_ms": round(float(np.mean(times_ms)), 2),
            }
        )
    return summary


def evaluate_mixed_optimization_suite(n_cases: int = 30, base_seed: int = 75_000) -> dict[str, Any]:
    """Mixed portfolio benchmark covering simple, moderate, contention, and infeasible instances.

    Evaluates feasibility, true infeasibility detection, and optimality gap strictly on
    feasible solutions separately from infeasibility.
    """
    cases: list[tuple[OptChallengeCase, bool, int | None]] = []  # (case, expect_feasible, gt_best_impact)
    per_regime = max(1, n_cases // 5)

    for idx in range(per_regime):
        rng = random.Random(base_seed + idx)
        # 1. Simple independent (greedy is optimal!)
        sched_s = [
            ScheduleActivity(
                activity_id="DEL-A",
                name="Deliver PO-A",
                activity_type="DELIVERY",
                duration_days=40,
                linked_po_id="PO-A",
            ),
            ScheduleActivity(
                activity_id="COM-S",
                name="Commission",
                activity_type="COMMISSIONING",
                duration_days=20,
                predecessors=["DEL-A"],
                is_milestone=True,
            ),
        ]
        pos_s = [
            PurchaseOrderRecord(
                po_id="PO-A",
                po_number="PO-SA",
                supplier="S1",
                equipment_id="EQ-A",
                equipment_category="switchgear",
                quantity=1,
                unit_cost_cents=5_000_000,
                total_cost_cents=5_000_000,
                committed_delivery_day=40,
                status="ISSUED",
            )
        ]
        cheap_c = rng.randint(4_000_000, 6_000_000)
        opts_s = [
            RecoveryActionOption(
                action_id="S-CHEAP",
                action_type="UPGRADE_EQUIPMENT",
                title="Standard Upgrade",
                target_po_id="PO-A",
                affected_activity_id="DEL-A",
                direct_cost_cents=cheap_c,
                delivery_day_override=42,
                resolves_requirements=["short_circuit_current_rating"],
                mutually_exclusive_group="G1",
                resource_units_required=1,
            ),
            RecoveryActionOption(
                action_id="S-SLOW",
                action_type="UPGRADE_EQUIPMENT",
                title="Slow Upgrade",
                target_po_id="PO-A",
                affected_activity_id="DEL-A",
                direct_cost_cents=cheap_c + 2_000_000,
                delivery_day_override=55,
                resolves_requirements=["short_circuit_current_rating"],
                mutually_exclusive_group="G1",
                resource_units_required=1,
            ),
        ]
        c1 = OptChallengeCase(
            f"MIX-SIMPLE-{idx + 1}",
            {"PO-A": {"short_circuit_current_rating"}},
            pos_s,
            [],
            sched_s,
            opts_s,
            30_000_000,
            2_000_000,
            8,
            60,
        )
        bf1 = _brute_force_opt(c1)
        cases.append((c1, True, bf1[0]))

    # 2..4 Reuse 3 contention / moderate / multi-branch challenge regimes cleanly
    challenge_slice = generate_opt_challenge_cases(n_cases=n_cases - 2 * per_regime, base_seed=base_seed + 1000)
    for c_ch in challenge_slice:
        bf_ch = _brute_force_opt(c_ch)
        cases.append((c_ch, True, bf_ch[0]))

    # 5. Truly infeasible instances (budget cap impossible or all options unapproved waivers)
    for idx in range(per_regime):
        sched_i = [
            ScheduleActivity(
                activity_id="DEL-I",
                name="Deliver PO-I",
                activity_type="DELIVERY",
                duration_days=40,
                linked_po_id="PO-I",
            ),
            ScheduleActivity(
                activity_id="COM-I",
                name="Commission",
                activity_type="COMMISSIONING",
                duration_days=20,
                predecessors=["DEL-I"],
                is_milestone=True,
            ),
        ]
        pos_i = [
            PurchaseOrderRecord(
                po_id="PO-I",
                po_number="PO-INF",
                supplier="S1",
                equipment_id="EQ-I",
                equipment_category="switchgear",
                quantity=1,
                unit_cost_cents=5_000_000,
                total_cost_cents=5_000_000,
                committed_delivery_day=40,
                status="ISSUED",
            )
        ]
        opts_i = [
            RecoveryActionOption(
                action_id="INF-WAIV",
                action_type="REQUEST_ENGINEERING_APPROVAL",
                title="Unapproved Safety Waiver",
                target_po_id="PO-I",
                direct_cost_cents=1_000_000,
                is_safety_critical_waiver=True,
                requires_engineering_approval=True,
                approval_granted=False,
                resolves_requirements=["short_circuit_current_rating"],
            ),
            RecoveryActionOption(
                action_id="INF-OVER",
                action_type="EXPEDITE_DELIVERY",
                title="Over-Budget Expedite",
                target_po_id="PO-I",
                affected_activity_id="DEL-I",
                direct_cost_cents=40_000_000,
                delivery_day_override=42,
                resolves_requirements=["short_circuit_current_rating"],
            ),
        ]
        c_inf = OptChallengeCase(
            f"MIX-INF-{idx + 1}",
            {"PO-I": {"short_circuit_current_rating"}},
            pos_i,
            [],
            sched_i,
            opts_i,
            15_000_000,
            2_000_000,
            6,
            60,
        )
        cases.append((c_inf, False, None))

    methods = ["greedy_cheapest", "greedy_min_delay", "coordinated_heuristic", "specripple_cpsat"]
    feas_total = sum(1 for _, exp_f, _ in cases if exp_f)
    inf_total = len(cases) - feas_total
    solvers_out: list[dict[str, Any]] = []

    for m in methods:
        feas_hits = 0
        inf_correct = 0
        gaps: list[float] = []
        times_ms: list[float] = []
        for case, exp_f, gt_imp in cases:
            t0 = time.perf_counter()
            if m == "specripple_cpsat":
                out = optimize_recovery_frontier(
                    violated_po_reqs=case.violated_po_reqs,
                    purchase_orders=case.purchase_orders,
                    inventory=case.inventory,
                    schedule=case.schedule,
                    recovery_options=case.options,
                    budget_cap_cents=case.budget_cap_cents,
                    daily_delay_cost_cents=case.daily_delay_cost_cents,
                    available_crew_units=case.available_crew_units,
                    baseline_completion_day=case.baseline_completion_day,
                )
                dt = (time.perf_counter() - t0) * 1000.0
                times_ms.append(dt)
                if not exp_f:
                    if out.status == "INFEASIBLE":
                        inf_correct += 1
                    continue
                if out.pareto_frontier:
                    rec = next((p for p in out.pareto_frontier if p.is_recommended), out.pareto_frontier[0])
                    chosen = [o for o in case.options if o.action_id in set(rec.selected_action_ids)]
                    ok, _, _, i_val = _check_plan_valid(chosen, case)
                else:
                    ok, i_val = False, 0
            else:
                ok, _, _, i_val = _run_greedy_mode(case, m)
                dt = (time.perf_counter() - t0) * 1000.0
                times_ms.append(dt)
                if not exp_f:
                    if not ok:
                        inf_correct += 1
                    continue

            if ok and gt_imp is not None:
                feas_hits += 1
                gaps.append(max(0.0, (i_val - gt_imp) / max(1, gt_imp) * 100.0))

        solvers_out.append(
            {
                "name": m,
                "feasible_subset_feasibility_rate": round(feas_hits / max(1, feas_total), 4),
                "infeasible_detection_rate": round(inf_correct / max(1, inf_total), 4),
                "mean_opt_gap_on_feasible_pct": round(float(np.mean(gaps)), 4) if gaps else None,
                "mean_runtime_ms": round(float(np.mean(times_ms)), 2),
            }
        )

    return {
        "n_cases": len(cases),
        "n_feasible_cases": feas_total,
        "n_infeasible_cases": inf_total,
        "solvers": solvers_out,
    }
