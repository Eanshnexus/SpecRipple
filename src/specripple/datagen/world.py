"""Truth-first synthetic world generator for construction procurement scenarios.

Distinguishes:
- Underlying truth (hidden equipment attributes, true compliance)
- Documented world (what datasheets, specs, addenda, POs, and schedules actually say)
- Ground truth labels (saved ONLY outside runtime input directories)
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any

from specripple.datagen.catalog import (
    DEV_TEMPLATE_FAMILIES,
    GENERALIZATION_MEP_PARAMS,
    PRIMARY_ELECTRICAL_PARAMS,
    SYNTHETIC_VENDORS,
    TEST_A_TEMPLATE_FAMILY,
    TEST_B_TEMPLATE_FAMILY,
    ParameterSpec,
)


@dataclass
class ClauseTruth:
    clause_id: str
    clause_number: str
    spec: ParameterSpec
    operator: str
    value: float | str | bool
    unit: str
    applies_to: list[str]
    condition_text: str = ""
    editorial_variant: int = 0
    qualifiers: dict[str, Any] = field(default_factory=dict)


@dataclass
class EquipmentTruth:
    equipment_id: str
    name: str
    category: str
    manufacturer: str
    model_number: str
    is_substitution_candidate: bool
    actual_attrs: dict[str, tuple[float | str | bool, str, dict[str, Any]]]
    withheld_params: set[str] = field(default_factory=set)
    conflicting_params: dict[str, tuple[float | str | bool, str]] = field(default_factory=dict)


@dataclass
class TruthWorld:
    project_id: str
    project_name: str
    split: str
    seed: int
    template_family: str
    budget_cap_cents: int
    daily_delay_cost_cents: int
    available_crew_units: int
    baseline_completion_day: int
    orig_clauses: list[ClauseTruth]
    rev_clauses: list[ClauseTruth]
    addendum_clauses: list[ClauseTruth]
    precedence_rules: list[dict[str, Any]]
    compound_constraints: list[dict[str, Any]]
    equipment: list[EquipmentTruth]
    purchase_orders: list[dict[str, Any]]
    submittals: list[dict[str, Any]]
    inventory: list[dict[str, Any]]
    schedule: list[dict[str, Any]]
    recovery_options: list[dict[str, Any]]
    expected_changes: list[dict[str, Any]]
    expected_evaluations: list[dict[str, Any]]
    expected_recovery: dict[str, Any]


def _independent_cpm_finish(
    schedule: list[dict[str, Any]], delivery_overrides: dict[str, int], duration_deltas: dict[str, int]
) -> int:
    """Independent reference CPM forward-pass evaluator for ground truth."""
    by_id = {act["activity_id"]: act for act in schedule}
    finish: dict[str, int] = {}

    def calc(aid: str) -> int:
        if aid in finish:
            return finish[aid]
        act = by_id[aid]
        preds = act["predecessors"]
        es = max((calc(p) for p in preds), default=0)
        dur = act["duration_days"] + duration_deltas.get(aid, 0)
        if act["activity_type"] == "DELIVERY" and act["linked_po_id"] in delivery_overrides:
            # Delivery completes at overridden delivery day or predecessor + duration
            ef = max(es + dur, delivery_overrides[act["linked_po_id"]])
        else:
            ef = es + dur
        finish[aid] = int(ef)
        return int(ef)

    return max((calc(aid) for aid in by_id), default=0)


def _brute_force_recovery_optimum(
    violated_po_reqs: dict[str, set[str]],
    unresolved_blocked: bool,
    recovery_options: list[dict[str, Any]],
    schedule: list[dict[str, Any]],
    inventory: list[dict[str, Any]],
    budget_cap_cents: int,
    daily_delay_cost_cents: int,
    baseline_completion_day: int,
    available_crew_units: int,
) -> dict[str, Any]:
    """Independent brute-force enumerator for small instances (ground truth)."""
    if unresolved_blocked and not violated_po_reqs:
        return {"status": "UNRESOLVED_BLOCKED", "frontier": []}
    if not violated_po_reqs:
        return {"status": "NO_ACTION_REQUIRED", "frontier": []}

    # Only enumerate if <= 14 options
    if len(recovery_options) > 14:
        return {"status": "ENUMERATION_SKIPPED_LARGE", "frontier": []}

    inv_avail = {inv["inventory_id"]: inv["quantity_available"] for inv in inventory}
    feasible_plans: list[dict[str, Any]] = []

    for mask in range(1, 1 << len(recovery_options)):
        chosen = [recovery_options[i] for i in range(len(recovery_options)) if (mask >> i) & 1]
        chosen_ids = {o["action_id"] for o in chosen}

        # Check availability, safety waivers, approval, budget, crew, mutual exclusion, dependencies
        if any(not o["supplier_available"] for o in chosen):
            continue
        if any(o["is_safety_critical_waiver"] and not o["approval_granted"] for o in chosen):
            continue
        if any(o["requires_engineering_approval"] and not o["approval_granted"] for o in chosen):
            continue
        if any(dep not in chosen_ids for o in chosen for dep in o["depends_on_action_ids"]):
            continue
        groups = [o["mutually_exclusive_group"] for o in chosen if o["mutually_exclusive_group"]]
        if len(groups) != len(set(groups)):
            continue
        if sum(o["resource_units_required"] for o in chosen) > available_crew_units:
            continue

        direct_cost = sum(o["direct_cost_cents"] for o in chosen)
        disruption_cost = sum(o["disruption_cost_cents"] for o in chosen)
        if direct_cost + disruption_cost > budget_cap_cents:
            continue

        # Check exclusive inventory
        inv_used: dict[str, int] = {}
        inv_ok = True
        for o in chosen:
            if o["inventory_id"]:
                inv_used[o["inventory_id"]] = inv_used.get(o["inventory_id"], 0) + 1
                if inv_used[o["inventory_id"]] > inv_avail.get(o["inventory_id"], 0):
                    inv_ok = False
                    break
        if not inv_ok:
            continue

        # Check all violated PO requirements are covered
        covered: dict[str, set[str]] = {po_id: set() for po_id in violated_po_reqs}
        delivery_overrides: dict[str, int] = {}
        duration_deltas: dict[str, int] = {}
        for o in chosen:
            po_id = o["target_po_id"]
            if po_id and po_id in covered:
                covered[po_id].update(o["resolves_requirements"])
            if po_id and o["delivery_day_override"] is not None:
                delivery_overrides[po_id] = o["delivery_day_override"]
            if o["affected_activity_id"] and o["lead_time_days"] != 0 and o["action_type"] == "RESCHEDULE_INSTALLATION":
                duration_deltas[o["affected_activity_id"]] = o["lead_time_days"]

        if any(not reqs.issubset(covered[po_id]) for po_id, reqs in violated_po_reqs.items()):
            continue

        comp_day = _independent_cpm_finish(schedule, delivery_overrides, duration_deltas)
        delay_days = max(0, comp_day - baseline_completion_day)
        total_impact = direct_cost + disruption_cost + delay_days * daily_delay_cost_cents
        feasible_plans.append(
            {
                "action_ids": sorted(chosen_ids),
                "direct_cost_cents": direct_cost,
                "disruption_cost_cents": disruption_cost,
                "delay_days": delay_days,
                "total_impact_cents": total_impact,
                "completion_day": comp_day,
            }
        )

    if not feasible_plans:
        return {"status": "INFEASIBLE", "frontier": []}

    # Compute Pareto non-dominated frontier on (direct_cost + disruption_cost, delay_days)
    frontier: list[dict[str, Any]] = []
    for p in feasible_plans:
        cost_p = p["direct_cost_cents"] + p["disruption_cost_cents"]
        dominated = any(
            (q["direct_cost_cents"] + q["disruption_cost_cents"] <= cost_p and q["delay_days"] <= p["delay_days"])
            and (q["direct_cost_cents"] + q["disruption_cost_cents"] < cost_p or q["delay_days"] < p["delay_days"])
            for q in feasible_plans
        )
        if not dominated:
            # Keep cheapest tie-breaker per (cost, delay)
            if not any(
                f["direct_cost_cents"] + f["disruption_cost_cents"] == cost_p and f["delay_days"] == p["delay_days"]
                for f in frontier
            ):
                frontier.append(p)

    frontier.sort(key=lambda x: (x["delay_days"], x["direct_cost_cents"]))
    best = min(frontier, key=lambda x: x["total_impact_cents"])
    return {
        "status": "OPTIMAL",
        "best_total_impact_cents": best["total_impact_cents"],
        "frontier": frontier[:5],
    }


def generate_truth_world(
    project_id: str,
    seed: int,
    split: str = "dev",
    template_family: str | None = None,
    domain_group: str = "electrical",
    preset: str | None = None,
    num_commitments: int = 4,
) -> TruthWorld:
    """Generate a complete self-consistent synthetic procurement world and independent ground truth."""
    rng = random.Random(seed)

    if template_family is None:
        if split == "test_a":
            template_family = TEST_A_TEMPLATE_FAMILY
        elif split == "test_b":
            template_family = TEST_B_TEMPLATE_FAMILY
        else:
            template_family = rng.choice(DEV_TEMPLATE_FAMILIES)

    is_flagship = preset == "flagship_dc"
    project_name = (
        "Project Meridian — Data Centre Expansion" if is_flagship else f"Synthetic Facility {project_id.upper()}"
    )

    param_pool = GENERALIZATION_MEP_PARAMS if domain_group == "mep" else PRIMARY_ELECTRICAL_PARAMS
    by_param = {p.parameter: p for p in param_pool}

    orig_clauses: list[ClauseTruth] = []
    rev_clauses: list[ClauseTruth] = []
    addendum_clauses: list[ClauseTruth] = []
    precedence_rules: list[dict[str, Any]] = []
    compound_constraints: list[dict[str, Any]] = []
    expected_changes: list[dict[str, Any]] = []

    if domain_group == "electrical":
        sccr_spec = by_param["short_circuit_current_rating"]
        ir_spec = by_param["interrupting_rating"]
        volt_spec = by_param["nominal_voltage"]
        amp_spec = by_param["continuous_current"]
        meter_spec = by_param["power_quality_metering"]

        orig_sccr = 50.0 if is_flagship else float(rng.choice([35, 42, 50]))
        rev_sccr = 65.0 if is_flagship else float(orig_sccr + rng.choice([15, 23]))
        orig_amp = 3000.0 if is_flagship else float(rng.choice([2000, 2500, 3000]))

        # 1. Voltage equivalent rewrite (480 V -> 0.48 kV)
        orig_clauses.append(
            ClauseTruth(
                "C-V1", "2.1.1", volt_spec, "==", 480.0, "V", ["switchgear", "distribution", "circuit_breakers"]
            )
        )
        rev_clauses.append(
            ClauseTruth(
                "C-V2", "2.1.1", volt_spec, "==", 0.48, "kV", ["switchgear", "distribution", "circuit_breakers"]
            )
        )
        expected_changes.append(
            {"parameter": "nominal_voltage", "change_category": "EQUIVALENT_REWRITE", "material_subtype": "NONE"}
        )

        # 2. Editorial + Reordered clause (Continuous bus ampacity: 3000 A -> 3.0 kA or editorial variant)
        orig_clauses.append(
            ClauseTruth(
                "C-A1", "2.1.2", amp_spec, ">=", orig_amp, "A", ["switchgear", "distribution"], editorial_variant=0
            )
        )
        rev_clauses.append(
            ClauseTruth(
                "C-A2",
                "2.2.4",
                amp_spec,
                ">=",
                orig_amp / 1000.0,
                "kA",
                ["switchgear", "distribution"],
                editorial_variant=1,
            )
        )
        expected_changes.append(
            {"parameter": "continuous_current", "change_category": "EQUIVALENT_REWRITE", "material_subtype": "NONE"}
        )

        # 3. Material tightened SCCR
        orig_clauses.append(
            ClauseTruth(
                "C-S1",
                "2.1.3",
                sccr_spec,
                ">=",
                orig_sccr,
                "kA",
                ["switchgear", "distribution"],
                qualifiers={"standard": "UL 1558"},
            )
        )
        rev_clauses.append(
            ClauseTruth(
                "C-S2",
                "2.1.3",
                sccr_spec,
                ">=",
                rev_sccr,
                "kA",
                ["switchgear", "distribution"],
                qualifiers={"standard": "UL 1558"},
            )
        )
        expected_changes.append(
            {
                "parameter": "short_circuit_current_rating",
                "change_category": "MATERIAL",
                "material_subtype": "TIGHTENED",
            }
        )

        # 4. Compound revision: Feeder Breaker Interrupting Rating
        orig_clauses.append(
            ClauseTruth(
                "C-IR1",
                "2.1.4",
                ir_spec,
                ">=",
                orig_sccr,
                "kA",
                ["circuit_breakers", "switchgear"],
                qualifiers={"standard": "IEEE C37.20.1"},
            )
        )
        rev_clauses.append(
            ClauseTruth(
                "C-IR2",
                "2.1.4",
                ir_spec,
                ">=",
                rev_sccr,
                "kA",
                ["circuit_breakers", "switchgear"],
                qualifiers={"standard": "IEEE C37.20.1"},
            )
        )
        compound_constraints.append(
            {
                "group_id": "CMP-SCCR-BREAKER",
                "trigger_parameter": "short_circuit_current_rating",
                "coupled_parameter": "interrupting_rating",
                "rule": "When switchgear SCCR >= 65 kA, feeder/main breakers must maintain interrupting rating >= 65 kA.",
            }
        )
        expected_changes.append(
            {"parameter": "interrupting_rating", "change_category": "MATERIAL", "material_subtype": "TIGHTENED"}
        )

        # 5. Obligation introduced (optional -> required metering) via Addendum with precedence
        orig_clauses.append(ClauseTruth("C-M1", "2.1.5", meter_spec, "optional", False, "", ["switchgear"]))
        rev_clauses.append(ClauseTruth("C-M2", "2.1.5", meter_spec, "optional", False, "", ["switchgear"]))
        addendum_clauses.append(ClauseTruth("C-M3", "ADD-2.1.5", meter_spec, "required", True, "", ["switchgear"]))
        precedence_rules.append(
            {
                "rule_id": "PREC-ADD-01",
                "higher_authority": "addendum",
                "lower_authority": "spec_revised",
                "scope": "switchgear",
                "description": "Engineering Addenda supersede Revised Base Specification within stated equipment scope.",
            }
        )
        expected_changes.append(
            {"parameter": "power_quality_metering", "change_category": "MATERIAL", "material_subtype": "INTRODUCED"}
        )

        # Optional ambiguous conflict in ~15% of non-flagship scenarios
        has_conflict = (not is_flagship) and (rng.random() < 0.15)
        if has_conflict:
            wt_spec = by_param["short_time_withstand_rating"]
            orig_clauses.append(
                ClauseTruth(
                    "C-W1",
                    "2.1.6",
                    wt_spec,
                    ">=",
                    50.0,
                    "kA",
                    ["switchgear"],
                    qualifiers={"duration_cycles": 30, "standard": "IEEE C37.20.1"},
                )
            )
            rev_clauses.append(
                ClauseTruth(
                    "C-W2",
                    "2.1.6",
                    wt_spec,
                    ">=",
                    65.0,
                    "kA",
                    ["switchgear"],
                    qualifiers={"duration_cycles": 30, "standard": "IEEE C37.20.1"},
                )
            )
            # Unscoped conflicting addendum without precedence override on withstand
            addendum_clauses.append(
                ClauseTruth(
                    "C-W3",
                    "ADD-2.1.6",
                    wt_spec,
                    ">=",
                    50.0,
                    "kA",
                    ["switchgear"],
                    qualifiers={"duration_cycles": 30, "standard": "IEEE C37.20.1"},
                )
            )
            precedence_rules.clear()  # Ambiguity: no established precedence!
            expected_changes.append(
                {
                    "parameter": "short_time_withstand_rating",
                    "change_category": "AMBIGUOUS",
                    "material_subtype": "CONFLICTING",
                }
            )

        target_sccr = rev_sccr
        target_amp = orig_amp
    else:
        # Test B MEP Generalization
        ups_spec = by_param["ups_capacity"]
        cool_spec = by_param["cooling_capacity"]
        gen_spec = by_param["generator_prime_power"]
        amb_spec = by_param["ambient_temperature"]

        orig_kw = float(rng.choice([500, 750]))
        rev_kw = orig_kw + 250.0
        orig_tons = float(rng.choice([200, 300]))
        rev_tons = orig_tons + 100.0

        orig_clauses.append(ClauseTruth("M-U1", "3.1.1", ups_spec, ">=", orig_kw, "kW", ["ups_systems"]))
        rev_clauses.append(ClauseTruth("M-U2", "3.1.1", ups_spec, ">=", rev_kw, "kW", ["ups_systems"]))
        expected_changes.append(
            {"parameter": "ups_capacity", "change_category": "MATERIAL", "material_subtype": "TIGHTENED"}
        )

        orig_clauses.append(
            ClauseTruth("M-C1", "3.1.2", cool_spec, ">=", orig_tons, "tons", ["chillers", "crah_units"])
        )
        rev_clauses.append(
            ClauseTruth("M-C2", "3.1.2", cool_spec, ">=", rev_tons * 3.51685, "kW", ["chillers", "crah_units"])
        )
        expected_changes.append(
            {"parameter": "cooling_capacity", "change_category": "MATERIAL", "material_subtype": "TIGHTENED"}
        )

        orig_clauses.append(ClauseTruth("M-G1", "3.1.3", gen_spec, ">=", 2000.0, "kW", ["generators"]))
        rev_clauses.append(ClauseTruth("M-G2", "3.1.3", gen_spec, ">=", 2.0, "MW", ["generators"]))
        expected_changes.append(
            {"parameter": "generator_prime_power", "change_category": "EQUIVALENT_REWRITE", "material_subtype": "NONE"}
        )

        orig_clauses.append(ClauseTruth("M-A1", "3.1.4", amb_spec, ">=", 40.0, "degC", ["ups_systems", "chillers"]))
        rev_clauses.append(
            ClauseTruth("M-A2", "3.1.4", amb_spec, ">=", 40.0, "degC", ["ups_systems", "chillers"], editorial_variant=1)
        )
        expected_changes.append(
            {"parameter": "ambient_temperature", "change_category": "EDITORIAL", "material_subtype": "NONE"}
        )
        target_sccr = rev_kw
        target_amp = orig_tons

    # Construct Equipment, POs, Submittals, Inventory, Schedule, Recovery
    equipment: list[EquipmentTruth] = []
    purchase_orders: list[dict[str, Any]] = []
    submittals: list[dict[str, Any]] = []
    inventory: list[dict[str, Any]] = []
    schedule: list[dict[str, Any]] = []
    recovery_options: list[dict[str, Any]] = []
    expected_evaluations: list[dict[str, Any]] = []

    vendors = rng.sample(SYNTHETIC_VENDORS, k=min(4, len(SYNTHETIC_VENDORS)))
    baseline_completion_day = 112 if is_flagship else rng.randint(95, 130)
    daily_delay_cost_cents = 3_500_000 if is_flagship else rng.choice([2_000_000, 2_500_000, 3_000_000])
    budget_cap_cents = 35_000_000 if is_flagship else rng.choice([30_000_000, 40_000_000])

    if domain_group == "electrical":
        # Role profiles:
        # 0: SATISFIED (high margin 80 kA, approved)
        # 1: VIOLATED (old 50 kA, critical path PO, requires recovery!)
        # 2: UNRESOLVED (missing SCCR on datasheet -> triggers RFI)
        # 3: SATISFIED but revalidation_required (circuit breaker pack, off critical path with float)
        # 4 (flagship only): UNRESOLVED AIC-vs-SCCR trap (breaker IR=65 kA, no assembly SCCR)
        count = max(4, num_commitments)
        if is_flagship:
            count = 5

        violated_po_reqs: dict[str, set[str]] = {}

        for idx in range(count):
            eq_id = f"EQ-{idx + 1:03d}"
            po_id = f"PO-{101 + idx}"
            sub_id = f"SUB-{101 + idx}"
            vendor = vendors[idx % len(vendors)]

            if idx == 0:
                # Satisfied high-margin switchgear
                eq_cat = "switchgear"
                eq_name = "Main LV Switchgear Lineup A" if is_flagship else f"Switchgear Package {idx + 1}"
                actual = {
                    "short_circuit_current_rating": (target_sccr + 15.0, "kA", {"standard": "UL 1558"}),
                    "interrupting_rating": (target_sccr + 15.0, "kA", {"standard": "IEEE C37.20.1"}),
                    "nominal_voltage": (480.0, "V", {}),
                    "continuous_current": (target_amp + 200.0, "A", {}),
                    "power_quality_metering": (True, "", {}),
                }
                withheld: set[str] = set()
                exp_state = "SATISFIED"
            elif idx == 1 or (idx > 4 and idx % 3 == 1):
                # Violated switchgear on critical path
                eq_cat = "switchgear"
                eq_name = "Data Hall B LV Switchgear" if is_flagship else f"Distribution Switchgear {idx + 1}"
                actual = {
                    "short_circuit_current_rating": (orig_sccr, "kA", {"standard": "UL 1558"}),
                    "interrupting_rating": (orig_sccr, "kA", {"standard": "IEEE C37.20.1"}),
                    "nominal_voltage": (480.0, "V", {}),
                    "continuous_current": (target_amp, "A", {}),
                    "power_quality_metering": (False, "", {}),
                }
                withheld = set()
                exp_state = "VIOLATED"
                violated_po_reqs[po_id] = {
                    "short_circuit_current_rating",
                    "interrupting_rating",
                    "power_quality_metering",
                }
            elif idx == 2 or (idx > 4 and idx % 3 == 2):
                # Missing datasheet evidence (hidden truth knows it's 65 kA, but datasheet omits SCCR!)
                eq_cat = "switchgear"
                eq_name = "Mechanical Plant Switchgear" if is_flagship else f"Auxiliary Switchgear {idx + 1}"
                actual = {
                    "short_circuit_current_rating": (target_sccr, "kA", {"standard": "UL 1558"}),
                    "interrupting_rating": (target_sccr, "kA", {"standard": "IEEE C37.20.1"}),
                    "nominal_voltage": (480.0, "V", {}),
                    "continuous_current": (target_amp, "A", {}),
                    "power_quality_metering": (True, "", {}),
                }
                withheld = {"short_circuit_current_rating"}
                exp_state = "UNRESOLVED"
            elif idx == 3 or (idx > 4 and idx % 3 == 0):
                # Circuit breakers pack: satisfies 65 kAIC, needs administrative revalidation, has schedule float
                eq_cat = "circuit_breakers"
                eq_name = "Tie & Feeder Breakers Pack" if is_flagship else f"Feeder Breaker Lot {idx + 1}"
                actual = {
                    "interrupting_rating": (target_sccr, "kA", {"standard": "IEEE C37.20.1"}),
                    "nominal_voltage": (480.0, "V", {}),
                    "continuous_current": (target_amp, "A", {}),
                }
                withheld = set()
                exp_state = "SATISFIED"
            else:
                # idx == 4 (flagship): AIC vs SCCR conflation trap
                eq_cat = "switchgear"
                eq_name = "UPS Input Switchgear Lineup E"
                actual = {
                    "short_circuit_current_rating": (orig_sccr, "kA", {"standard": "UL 1558"}),
                    "interrupting_rating": (target_sccr, "kA", {"standard": "IEEE C37.20.1"}),
                    "nominal_voltage": (480.0, "V", {}),
                    "continuous_current": (target_amp, "A", {}),
                    "power_quality_metering": (True, "", {}),
                }
                withheld = {"short_circuit_current_rating"}
                exp_state = "UNRESOLVED"

            equipment.append(
                EquipmentTruth(
                    equipment_id=eq_id,
                    name=eq_name,
                    category=eq_cat,
                    manufacturer=vendor,
                    model_number=f"MOD-{seed % 1000}-{idx + 1:02d}",
                    is_substitution_candidate=False,
                    actual_attrs=dict(actual),  # type: ignore[arg-type]
                    withheld_params=withheld,
                )
            )
            qty = 2 if (is_flagship and idx == 1) else 1
            deliv_day = 55 if idx == 1 else (48 + (idx % 5) * 4)
            purchase_orders.append(
                {
                    "po_id": po_id,
                    "po_number": f"PO-2026-{1001 + idx}",
                    "supplier": vendor,
                    "equipment_id": eq_id,
                    "equipment_category": eq_cat,
                    "quantity": qty,
                    "unit_cost_cents": 8_500_000,
                    "total_cost_cents": 8_500_000 * qty,
                    "committed_delivery_day": deliv_day,
                    "status": "IN_MANUFACTURING",
                    "amendment_allowed": True,
                }
            )
            submittals.append(
                {
                    "submittal_id": sub_id,
                    "equipment_id": eq_id,
                    "po_id": po_id,
                    "status": "APPROVED",
                    "approved_spec_version": "1.0",
                    "approval_date": "2026-10-15",
                    "invalidated_by_material_change": True,
                    "revalidation_lead_days": 7,
                }
            )
            expected_evaluations.append(
                {
                    "po_id": po_id,
                    "equipment_id": eq_id,
                    "expected_overall_state": exp_state,
                    "revalidation_expected": True,
                }
            )

        # Valid Substitution Candidate + Inventory Item
        sub_eq_id = "EQ-SUB-900"
        equipment.append(
            EquipmentTruth(
                equipment_id=sub_eq_id,
                name="Certified 65kA Modular Switchgear Alt",
                category="switchgear",
                manufacturer=vendors[-1],
                model_number=f"ALT-{seed % 900}-65K",
                is_substitution_candidate=True,
                actual_attrs={
                    "short_circuit_current_rating": (target_sccr, "kA", {"standard": "UL 1558"}),
                    "interrupting_rating": (target_sccr, "kA", {"standard": "IEEE C37.20.1"}),
                    "nominal_voltage": (480.0, "V", {}),
                    "continuous_current": (target_amp, "A", {}),
                    "power_quality_metering": (True, "", {}),
                },
            )
        )
        inventory.append(
            {
                "inventory_id": "INV-01",
                "equipment_id": sub_eq_id,
                "equipment_category": "switchgear",
                "quantity_available": 1,
                "allocated_to_po_id": None,
                "location": "Regional Staging Yard (Synthetic)",
                "unit_value_cents": 9_000_000,
                "delivery_days": 5,
            }
        )

        # Schedule Network (Critical path through PO-102, float on PO-104)
        # Keep baseline clean: Day 55 delivery + 32 install + 25 comm = 112
        m_deliv = "ACT-DELIV-102"
        m_inst = "ACT-INST-102"
        m_comm = "ACT-COMM-102"
        f_deliv = "ACT-DELIV-104"
        f_inst = "ACT-INST-104"
        schedule.extend(
            [
                {
                    "activity_id": m_deliv,
                    "name": "Deliver Critical Switchgear (PO-102)",
                    "activity_type": "DELIVERY",
                    "duration_days": 55,
                    "predecessors": [],
                    "linked_po_id": "PO-102",
                    "linked_equipment_id": "EQ-002",
                    "is_milestone": False,
                },
                {
                    "activity_id": m_inst,
                    "name": "Install & Terminate Hall B Switchgear",
                    "activity_type": "INSTALLATION",
                    "duration_days": 32,
                    "predecessors": [m_deliv],
                    "linked_po_id": "PO-102",
                    "linked_equipment_id": "EQ-002",
                    "is_milestone": False,
                },
                {
                    "activity_id": f_deliv,
                    "name": "Deliver Feeder Breakers (PO-104)",
                    "activity_type": "DELIVERY",
                    "duration_days": 48,
                    "predecessors": [],
                    "linked_po_id": "PO-104",
                    "linked_equipment_id": "EQ-004",
                    "is_milestone": False,
                },
                {
                    "activity_id": f_inst,
                    "name": "Install Feeder Breakers (Float Available)",
                    "activity_type": "INSTALLATION",
                    "duration_days": 14,
                    "predecessors": [f_deliv],
                    "linked_po_id": "PO-104",
                    "linked_equipment_id": "EQ-004",
                    "is_milestone": False,
                },
                {
                    "activity_id": m_comm,
                    "name": "Integrated Commissioning & Energization",
                    "activity_type": "COMMISSIONING",
                    "duration_days": baseline_completion_day - 87,
                    "predecessors": [m_inst, f_inst],
                    "linked_po_id": None,
                    "linked_equipment_id": None,
                    "is_milestone": True,
                },
            ]
        )

        # Recovery options for PO-102
        reqs_102 = ["short_circuit_current_rating", "interrupting_rating", "power_quality_metering"]
        recovery_options.extend(
            [
                {
                    "action_id": "OPT-WAIVER-CHEAP",
                    "action_type": "REQUEST_ENGINEERING_APPROVAL",
                    "title": "Unapproved Safety-Critical 50 kA Deviation Waiver",
                    "target_po_id": "PO-102",
                    "target_equipment_id": "EQ-002",
                    "replacement_equipment_id": None,
                    "inventory_id": None,
                    "affected_activity_id": m_deliv,
                    "direct_cost_cents": 1_200_000,
                    "disruption_cost_cents": 0,
                    "lead_time_days": 0,
                    "delivery_day_override": 55,
                    "requires_engineering_approval": True,
                    "approval_granted": False,
                    "is_safety_critical_waiver": True,
                    "resolves_requirements": reqs_102,
                    "satisfies_quantity": 2,
                    "mutually_exclusive_group": None,
                    "depends_on_action_ids": [],
                    "supplier_available": True,
                    "resource_units_required": 0,
                },
                {
                    "action_id": "OPT-UPGRADE-OEM",
                    "action_type": "UPGRADE_EQUIPMENT",
                    "title": "OEM Factory Bus Upgrade to 65 kA + Metering (PO-102)",
                    "target_po_id": "PO-102",
                    "target_equipment_id": "EQ-002",
                    "replacement_equipment_id": sub_eq_id,
                    "inventory_id": None,
                    "affected_activity_id": m_deliv,
                    "direct_cost_cents": 14_500_000,
                    "disruption_cost_cents": 0,
                    "lead_time_days": 18,
                    "delivery_day_override": 73,
                    "requires_engineering_approval": False,
                    "approval_granted": True,
                    "is_safety_critical_waiver": False,
                    "resolves_requirements": reqs_102,
                    "satisfies_quantity": 2,
                    "mutually_exclusive_group": "PO-102-CORE",
                    "depends_on_action_ids": [],
                    "supplier_available": True,
                    "resource_units_required": 2,
                },
                {
                    "action_id": "OPT-SPLIT-INV-ALT",
                    "action_type": "REALLOCATE_INVENTORY",
                    "title": "Split Package: Reallocate 1 Yard Unit + 1 Alt Vendor Expedite",
                    "target_po_id": "PO-102",
                    "target_equipment_id": "EQ-002",
                    "replacement_equipment_id": sub_eq_id,
                    "inventory_id": "INV-01",
                    "affected_activity_id": m_deliv,
                    "direct_cost_cents": 16_000_000,
                    "disruption_cost_cents": 1_500_000,
                    "lead_time_days": 9,
                    "delivery_day_override": 64,
                    "requires_engineering_approval": False,
                    "approval_granted": True,
                    "is_safety_critical_waiver": False,
                    "resolves_requirements": reqs_102,
                    "satisfies_quantity": 2,
                    "mutually_exclusive_group": "PO-102-CORE",
                    "depends_on_action_ids": [],
                    "supplier_available": True,
                    "resource_units_required": 3,
                },
                {
                    "action_id": "OPT-EXPEDITE-FULL",
                    "action_type": "REORDER_ALT_SUPPLIER",
                    "title": "Full Expedited Reorder from Backup Vendor (Air-Freight)",
                    "target_po_id": "PO-102",
                    "target_equipment_id": "EQ-002",
                    "replacement_equipment_id": sub_eq_id,
                    "inventory_id": None,
                    "affected_activity_id": m_deliv,
                    "direct_cost_cents": 23_000_000,
                    "disruption_cost_cents": 2_000_000,
                    "lead_time_days": 4,
                    "delivery_day_override": 59,
                    "requires_engineering_approval": False,
                    "approval_granted": True,
                    "is_safety_critical_waiver": False,
                    "resolves_requirements": reqs_102,
                    "satisfies_quantity": 2,
                    "mutually_exclusive_group": "PO-102-CORE",
                    "depends_on_action_ids": [],
                    "supplier_available": True,
                    "resource_units_required": 2,
                },
                {
                    "action_id": "OPT-RESCHED-CREW",
                    "action_type": "RESCHEDULE_INSTALLATION",
                    "title": "Parallel Double-Shift Switchgear Installation Crew",
                    "target_po_id": "PO-102",
                    "target_equipment_id": "EQ-002",
                    "replacement_equipment_id": None,
                    "inventory_id": None,
                    "affected_activity_id": m_inst,
                    "direct_cost_cents": 0,
                    "disruption_cost_cents": 1_800_000,
                    "lead_time_days": -4,
                    "delivery_day_override": None,
                    "requires_engineering_approval": False,
                    "approval_granted": True,
                    "is_safety_critical_waiver": False,
                    "resolves_requirements": [],
                    "satisfies_quantity": None,
                    "mutually_exclusive_group": None,
                    "depends_on_action_ids": ["OPT-UPGRADE-OEM"],
                    "supplier_available": True,
                    "resource_units_required": 4,
                },
                {
                    "action_id": "OPT-BUDGET-OVER",
                    "action_type": "EXPEDITE_DELIVERY",
                    "title": "Dedicated Charter Flight Custom Build (Over Budget Cap)",
                    "target_po_id": "PO-102",
                    "target_equipment_id": "EQ-002",
                    "replacement_equipment_id": sub_eq_id,
                    "inventory_id": None,
                    "affected_activity_id": m_deliv,
                    "direct_cost_cents": budget_cap_cents + 7_000_000,
                    "disruption_cost_cents": 0,
                    "lead_time_days": 0,
                    "delivery_day_override": 55,
                    "requires_engineering_approval": False,
                    "approval_granted": True,
                    "is_safety_critical_waiver": False,
                    "resolves_requirements": reqs_102,
                    "satisfies_quantity": 2,
                    "mutually_exclusive_group": "PO-102-CORE",
                    "depends_on_action_ids": [],
                    "supplier_available": True,
                    "resource_units_required": 2,
                },
            ]
        )

        # Compute independent brute force optimum
        expected_recovery = _brute_force_recovery_optimum(
            violated_po_reqs=violated_po_reqs,
            unresolved_blocked=False,  # PO-102 has concrete recovery; unresolved POs emit RFIs separately
            recovery_options=recovery_options,
            schedule=schedule,
            inventory=inventory,
            budget_cap_cents=budget_cap_cents,
            daily_delay_cost_cents=daily_delay_cost_cents,
            baseline_completion_day=baseline_completion_day,
            available_crew_units=10,
        )
    else:
        # MEP Test B domain
        violated_po_reqs = {}
        for idx, (cat, pname, punit, req_val, obs_val, state) in enumerate(
            [
                ("ups_systems", "ups_capacity", "kW", target_sccr, target_sccr + 100.0, "SATISFIED"),
                ("ups_systems", "ups_capacity", "kW", target_sccr, target_sccr - 200.0, "VIOLATED"),
                ("chillers", "cooling_capacity", "tons", target_amp + 100.0, target_amp, "UNRESOLVED"),  # withheld
                ("generators", "generator_prime_power", "kW", 2000.0, 2250.0, "SATISFIED"),
            ]
        ):
            eq_id = f"EQ-MEP-{idx + 1:03d}"
            po_id = f"PO-MEP-{101 + idx}"
            withheld = {"cooling_capacity"} if state == "UNRESOLVED" else set()
            mep_attrs: dict[str, tuple[float | str | bool, str, dict[str, Any]]] = {
                pname: (float(obs_val), punit, {}),
                "ambient_temperature": (42.0, "degC", {}),
            }
            equipment.append(
                EquipmentTruth(
                    equipment_id=eq_id,
                    name=f"{cat.replace('_', ' ').title()} Unit {idx + 1}",
                    category=cat,
                    manufacturer=vendors[idx % len(vendors)],
                    model_number=f"MEP-{seed % 900}-{idx + 1:02d}",
                    is_substitution_candidate=False,
                    actual_attrs=mep_attrs,
                    withheld_params=withheld,
                )
            )
            purchase_orders.append(
                {
                    "po_id": po_id,
                    "po_number": f"PO-MEP-{1001 + idx}",
                    "supplier": vendors[idx % len(vendors)],
                    "equipment_id": eq_id,
                    "equipment_category": cat,
                    "quantity": 1,
                    "unit_cost_cents": 12_000_000,
                    "total_cost_cents": 12_000_000,
                    "committed_delivery_day": 60,
                    "status": "IN_MANUFACTURING",
                    "amendment_allowed": True,
                }
            )
            submittals.append(
                {
                    "submittal_id": f"SUB-MEP-{101 + idx}",
                    "equipment_id": eq_id,
                    "po_id": po_id,
                    "status": "APPROVED",
                    "approved_spec_version": "1.0",
                    "approval_date": "2026-10-20",
                    "invalidated_by_material_change": True,
                    "revalidation_lead_days": 5,
                }
            )
            if state == "VIOLATED":
                violated_po_reqs[po_id] = {pname}
            expected_evaluations.append(
                {
                    "po_id": po_id,
                    "equipment_id": eq_id,
                    "expected_overall_state": state,
                    "revalidation_expected": True,
                }
            )

        schedule.extend(
            [
                {
                    "activity_id": "ACT-MEP-DELIV",
                    "name": "Deliver UPS Module (PO-MEP-102)",
                    "activity_type": "DELIVERY",
                    "duration_days": 60,
                    "predecessors": [],
                    "linked_po_id": "PO-MEP-102",
                    "linked_equipment_id": "EQ-MEP-002",
                    "is_milestone": False,
                },
                {
                    "activity_id": "ACT-MEP-INST",
                    "name": "Install & Commission MEP Package",
                    "activity_type": "COMMISSIONING",
                    "duration_days": baseline_completion_day - 60,
                    "predecessors": ["ACT-MEP-DELIV"],
                    "linked_po_id": "PO-MEP-102",
                    "linked_equipment_id": "EQ-MEP-002",
                    "is_milestone": True,
                },
            ]
        )
        recovery_options.append(
            {
                "action_id": "OPT-MEP-UPG",
                "action_type": "UPGRADE_EQUIPMENT",
                "title": "Upgrade UPS Power Module Rating",
                "target_po_id": "PO-MEP-102",
                "target_equipment_id": "EQ-MEP-002",
                "replacement_equipment_id": None,
                "inventory_id": None,
                "affected_activity_id": "ACT-MEP-DELIV",
                "direct_cost_cents": 11_000_000,
                "disruption_cost_cents": 0,
                "lead_time_days": 10,
                "delivery_day_override": 70,
                "requires_engineering_approval": False,
                "approval_granted": True,
                "is_safety_critical_waiver": False,
                "resolves_requirements": ["ups_capacity"],
                "satisfies_quantity": 1,
                "mutually_exclusive_group": None,
                "depends_on_action_ids": [],
                "supplier_available": True,
                "resource_units_required": 2,
            }
        )
        expected_recovery = _brute_force_recovery_optimum(
            violated_po_reqs=violated_po_reqs,
            unresolved_blocked=False,
            recovery_options=recovery_options,
            schedule=schedule,
            inventory=inventory,
            budget_cap_cents=budget_cap_cents,
            daily_delay_cost_cents=daily_delay_cost_cents,
            baseline_completion_day=baseline_completion_day,
            available_crew_units=10,
        )

    return TruthWorld(
        project_id=project_id,
        project_name=project_name,
        split=split,
        seed=seed,
        template_family=template_family,
        budget_cap_cents=budget_cap_cents,
        daily_delay_cost_cents=daily_delay_cost_cents,
        available_crew_units=10,
        baseline_completion_day=baseline_completion_day,
        orig_clauses=orig_clauses,
        rev_clauses=rev_clauses,
        addendum_clauses=addendum_clauses,
        precedence_rules=precedence_rules,
        compound_constraints=compound_constraints,
        equipment=equipment,
        purchase_orders=purchase_orders,
        submittals=submittals,
        inventory=inventory,
        schedule=schedule,
        recovery_options=recovery_options,
        expected_changes=expected_changes,
        expected_evaluations=expected_evaluations,
        expected_recovery=expected_recovery,
    )
