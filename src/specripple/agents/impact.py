"""Impact Intelligence specialist agent.

Constructs an evidence-backed typed dependency graph, performs selective 3-state
compliance evaluation (SATISFIED / VIOLATED / UNRESOLVED), verifies all source
citations independently, checks approval invalidation and CPM float, and drafts
targeted RFIs for unresolved findings.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Literal

from specripple.compliance.evaluator import (
    compute_heuristic_confidence,
    evaluate_requirement_against_equipment,
    extract_confidence_features,
)
from specripple.confidence.calibrator import ConfidenceCalibrator
from specripple.evidence_check import verify_finding_evidence
from specripple.ingestion.snapshot import GLOBAL_SNAPSHOT_STORE, SnapshotStore
from specripple.scheduling.cpm import compute_cpm_schedule
from specripple.schemas.evidence import EscalationInfo, FindingContract, RfiDraft
from specripple.schemas.impact import (
    GraphEdge,
    GraphNode,
    ImpactIntelligenceOutput,
    RequirementCommitmentEvaluation,
    ScheduleImpactSummary,
)
from specripple.schemas.procurement import ProjectBundle, SubmittalApprovalRecord
from specripple.schemas.requirements import DeltaIntelligenceOutput, RequirementChange


def _overall_po_status(states: list[str]) -> Literal["SATISFIED", "VIOLATED", "UNRESOLVED", "UNAFFECTED"]:
    if not states:
        return "UNAFFECTED"
    if "VIOLATED" in states:
        return "VIOLATED"
    if "UNRESOLVED" in states:
        return "UNRESOLVED"
    return "SATISFIED"


def run_impact_intelligence(
    bundle: ProjectBundle,
    delta_output: DeltaIntelligenceOutput,
    project_dir: Path,
    filepath_map: dict[str, str],
    enable_evidence_gating: bool = True,
    apply_compound: bool = True,
    calibrator: ConfidenceCalibrator | None = None,
    snapshot_store: SnapshotStore | None = None,
) -> ImpactIntelligenceOutput:
    """Execute Impact Intelligence using Delta output + ingested ProjectBundle."""
    t0 = time.perf_counter()
    snap_store = snapshot_store or GLOBAL_SNAPSHOT_STORE
    run_snapshots: dict[tuple[str, str], Any] = {}

    eq_by_id = {eq.equipment_id: eq for eq in bundle.equipment}
    po_by_eq: dict[str, list[Any]] = {}
    for po in bundle.purchase_orders:
        po_by_eq.setdefault(po.equipment_id, []).append(po)

    sub_by_po: dict[str, SubmittalApprovalRecord] = {}
    sub_by_eq: dict[str, SubmittalApprovalRecord] = {}
    for sub in bundle.submittals:
        if sub.po_id:
            sub_by_po[sub.po_id] = sub
        sub_by_eq[sub.equipment_id] = sub

    # Evaluate MATERIAL, AMBIGUOUS, and EQUIVALENT_REWRITE changes.
    # EQUIVALENT_REWRITE verifies preserved compliance without triggering revalidation.
    relevant_changes: list[RequirementChange] = [
        c
        for c in delta_output.changes
        if c.change_category in ("MATERIAL", "AMBIGUOUS", "EQUIVALENT_REWRITE")
        and (apply_compound or c.compound_group_id is None or c.parameter == "short_circuit_current_rating")
    ]

    evaluations: list[RequirementCommitmentEvaluation] = []
    rfi_drafts: list[RfiDraft] = []
    rfi_counter = 0

    # Evaluate each committed PO against applicable changed requirements
    po_states: dict[str, list[str]] = {po.po_id: [] for po in bundle.purchase_orders}
    eq_states: dict[str, list[str]] = {eq.equipment_id: [] for eq in bundle.equipment}
    req_states: dict[str, list[str]] = {}

    for po in bundle.purchase_orders:
        eq = eq_by_id.get(po.equipment_id)
        if eq is None:
            continue
        sub_rec: SubmittalApprovalRecord | None = sub_by_po.get(po.po_id) or sub_by_eq.get(po.equipment_id)

        for chg in relevant_changes:
            req = chg.revised_requirement or chg.original_requirement
            if req is None:
                continue
            # Scope check: only apply requirement if equipment category is in applies_to
            if req.applies_to and eq.category not in req.applies_to:
                continue

            req_states.setdefault(req.requirement_id, [])

            if chg.change_category == "AMBIGUOUS":
                eval_state: Literal["SATISFIED", "VIOLATED", "UNRESOLVED"] = "UNRESOLVED"
                ev_list = list(chg.evidence)
                trace = [
                    f"Requirement change '{chg.change_id}' is AMBIGUOUS: {chg.ambiguous_reason or chg.explanation}"
                ]
                obs_val: float | str | bool | None = None
                obs_unit: str | None = None
                ev_conflict = True
                conf_details: str | None = chg.ambiguous_reason
                missing_reason: str | None = chg.ambiguous_reason or "Ambiguous specification requirement."
            else:
                res = evaluate_requirement_against_equipment(req, eq)
                eval_state = res.state
                ev_list = res.evidence
                trace = list(res.reasoning_trace)
                obs_val = res.observed_value
                obs_unit = res.observed_unit
                ev_conflict = res.evidence_conflict
                conf_details = res.conflict_details
                missing_reason = res.missing_reason

            # Independent evidence verification gate: uses each EvidenceItem.claimed_value
            # so multi-span AMBIGUOUS citations verify cleanly against their own source values.
            ev_status, ev_validations = verify_finding_evidence(
                evidence_items=ev_list,
                project_dir=project_dir,
                filepath_map=filepath_map,
                expected_values=None,
                claim_tokens=[req.parameter.replace("_", " "), str(req.value or ""), str(obs_val or "")],
                snapshot_store=snap_store,
                run_snapshots=run_snapshots,
            )

            if enable_evidence_gating and ev_status == "failed" and eval_state != "UNRESOLVED":
                eval_state = "UNRESOLVED"
                trace.append("Evidence verification gate failed; downgrading certainty to UNRESOLVED.")
                missing_reason = "Independent evidence verification failed for cited source span."

            features = extract_confidence_features(
                req=req,
                eval_res=evaluate_requirement_against_equipment(req, eq)
                if chg.change_category != "AMBIGUOUS"
                else type(
                    "Tmp",
                    (),
                    {
                        "observed_value": None,
                        "missing_reason": missing_reason,
                        "evidence_conflict": True,
                    },
                )(),
                ev_validation_status=ev_status,
                alignment_score=chg.alignment_score,
            )

            if calibrator is not None:
                conf = calibrator.predict_proba(features)
                conf_type: Literal["calibrated", "heuristic_raw"] = "calibrated"
                esc_thresh = calibrator.escalation_threshold
            else:
                conf = compute_heuristic_confidence(features)
                conf_type = "heuristic_raw"
                esc_thresh = 0.72

            reval_req = bool(sub_rec and sub_rec.invalidated_by_material_change and chg.change_category == "MATERIAL")
            proc_amend = eval_state == "VIOLATED"
            # Technical escalation (RFI) occurs strictly for UNRESOLVED findings, conflicts, or low confidence;
            # administrative submittal revalidation on SATISFIED items does NOT create an RFI.
            escalate = (eval_state == "UNRESOLVED") or (conf < esc_thresh) or ev_conflict

            escalation: EscalationInfo | None = None
            if escalate:
                rfi_counter += 1
                rfi_id = f"RFI-{rfi_counter:03d}"
                rfi = RfiDraft(
                    rfi_id=rfi_id,
                    subject=f"Clarify {req.parameter.replace('_', ' ')} for {po.po_number} ({eq.equipment_id})",
                    affected_record_id=po.po_id,
                    affected_record_type="PurchaseOrder",
                    requirement_id=req.requirement_id,
                    missing_parameter=req.parameter,
                    question=(
                        f"Please provide certified documentation establishing {req.parameter} "
                        f"({req.rating_semantic}) for {eq.name} ({eq.model_number}) under {po.po_number}. "
                        f"Reason: {missing_reason or 'Confidence below escalation threshold.'}"
                    ),
                    responsible_party=po.supplier,
                    required_evidence=(
                        f"Certified UL/IEEE test report or stamped vendor datasheet stating {req.parameter} "
                        f"{req.operator} {req.value} {req.unit or ''}."
                    ),
                    operational_consequence=(
                        f"Procurement compliance for {po.po_number} remains UNRESOLVED; "
                        "delivery release and installation cannot be verified."
                    ),
                    priority="HIGH",
                    status="DRAFT",
                )
                rfi_drafts.append(rfi)
                escalation = EscalationInfo(
                    reason=missing_reason or f"Confidence {conf:.2f} below threshold {esc_thresh:.2f}.",
                    rfi_draft=rfi,
                )

            finding = FindingContract(
                finding_id=f"FIND-{len(evaluations) + 1:04d}",
                status=eval_state,
                confidence=conf,
                confidence_type=conf_type,
                evidence=ev_list,
                evidence_validations=ev_validations,
                reasoning_trace=trace,
                evidence_validation_status=ev_status,  # type: ignore[arg-type]
                escalate=escalate,
                escalation=escalation,
            )

            eval_rec = RequirementCommitmentEvaluation(
                eval_id=f"EVAL-{len(evaluations) + 1:04d}",
                requirement_id=req.requirement_id,
                change_id=chg.change_id,
                equipment_id=eq.equipment_id,
                po_id=po.po_id,
                submittal_id=sub_rec.submittal_id if sub_rec else None,
                compliance_state=eval_state,
                affected=(eval_state != "SATISFIED" or reval_req),
                revalidation_required=reval_req,
                procurement_amendment_required=proc_amend,
                schedule_risk=(eval_state in {"VIOLATED", "UNRESOLVED"}),
                human_review_required=escalate,
                evidence_conflict=ev_conflict,
                conflict_details=conf_details,
                observed_value=obs_val,
                observed_unit=obs_unit,
                required_value=req.value,
                required_unit=req.unit,
                confidence_features=features,
                finding=finding,
            )
            evaluations.append(eval_rec)
            po_states[po.po_id].append(eval_state)
            eq_states[eq.equipment_id].append(eval_state)
            req_states[req.requirement_id].append(eval_state)

    # Schedule CPM Analysis (Baseline + Revalidation / Unmitigated)
    baseline_finish, baseline_sched = compute_cpm_schedule(bundle.schedule)
    sched_by_id = {s.activity_id: s for s in baseline_sched}
    affected_acts: list[str] = []
    float_absorbed: list[str] = []
    crit_acts: list[str] = [s.activity_id for s in baseline_sched if s.is_critical]
    sched_notes: list[str] = []

    # Check whether administrative revalidation on SATISFIED POs is absorbed by schedule float
    reval_deltas: dict[str, int] = {}
    for po in bundle.purchase_orders:
        ov_status = _overall_po_status(po_states[po.po_id])
        sub_rev: SubmittalApprovalRecord | None = sub_by_po.get(po.po_id)
        for act in bundle.schedule:
            if act.linked_po_id == po.po_id:
                s_res = sched_by_id[act.activity_id]
                if ov_status in {"VIOLATED", "UNRESOLVED"}:
                    affected_acts.append(act.activity_id)
                    sched_notes.append(f"{act.activity_id} ({po.po_id}) at {ov_status} risk.")
                elif ov_status == "SATISFIED" and sub_rev and sub_rev.invalidated_by_material_change:
                    if s_res.total_float >= sub_rev.revalidation_lead_days:
                        float_absorbed.append(act.activity_id)
                        sched_notes.append(
                            f"{act.activity_id} ({po.po_id}) administrative revalidation "
                            f"({sub_rev.revalidation_lead_days}d) absorbed by {s_res.total_float}d total float."
                        )
                    else:
                        reval_deltas[act.activity_id] = sub_rev.revalidation_lead_days
                        affected_acts.append(act.activity_id)

    unmit_finish, _ = compute_cpm_schedule(bundle.schedule, duration_deltas=reval_deltas)
    sched_impact = ScheduleImpactSummary(
        baseline_completion_day=baseline_finish,
        unmitigated_completion_day=unmit_finish,
        unmitigated_delay_days=max(0, unmit_finish - baseline_finish),
        affected_activities=sorted(set(affected_acts)),
        critical_path_activities=crit_acts,
        float_absorbed_activities=sorted(set(float_absorbed)),
        notes=sched_notes,
    )

    # Build Typed Dependency Graph (Spec -> Requirement -> Equipment -> PO -> Approval / Inventory -> Schedule)
    nodes: list[GraphNode] = []
    edges: list[GraphEdge] = []
    edge_seq = 0

    def add_edge(
        src: str,
        tgt: str,
        etype: Any,
        status: Any = "UNAFFECTED",
        origin: str = "project_data",
        ev: list[Any] | None = None,
    ) -> None:
        nonlocal edge_seq
        edge_seq += 1
        edges.append(
            GraphEdge(
                edge_id=f"EDGE-{edge_seq:04d}",
                source=src,
                target=tgt,
                edge_type=etype,
                status=status,
                origin=origin,
                evidence=ev or [],
            )
        )

    spec_node_id = "SPEC-REV-LATEST"
    nodes.append(
        GraphNode(
            node_id=spec_node_id,
            node_type="SPECIFICATION",
            label="Effective Spec (Rev 2.0 + Addenda)",
            status="UNAFFECTED",
        )
    )

    for chg in relevant_changes:
        req = chg.revised_requirement or chg.original_requirement
        if req is None:
            continue
        r_states = req_states.get(req.requirement_id, [])
        r_stat = _overall_po_status(r_states)
        nodes.append(
            GraphNode(
                node_id=req.requirement_id,
                node_type="REQUIREMENT",
                label=f"{req.clause_number}: {req.parameter} {req.operator} {req.value} {req.unit or ''}".strip(),
                status=r_stat,
                metadata={"change_category": chg.change_category, "material_subtype": chg.material_subtype},
            )
        )
        add_edge(
            spec_node_id,
            req.requirement_id,
            "REVISION_SUPERSEDES",
            status=r_stat,
            origin=req.document_id,
            ev=chg.evidence,
        )

    for eq in bundle.equipment:
        if eq.is_substitution_candidate:
            continue
        eq_stat = _overall_po_status(eq_states.get(eq.equipment_id, []))
        nodes.append(
            GraphNode(
                node_id=eq.equipment_id,
                node_type="EQUIPMENT",
                label=f"{eq.equipment_id}: {eq.name}",
                status=eq_stat,
                metadata={"category": eq.category, "manufacturer": eq.manufacturer, "model": eq.model_number},
            )
        )

    for ev_rec in evaluations:
        add_edge(
            ev_rec.requirement_id,
            ev_rec.equipment_id,
            "REQUIREMENT_APPLIES_TO",
            status=ev_rec.compliance_state,
            origin="compliance_evaluation",
            ev=ev_rec.finding.evidence,
        )

    for po in bundle.purchase_orders:
        po_stat = _overall_po_status(po_states[po.po_id])
        nodes.append(
            GraphNode(
                node_id=po.po_id,
                node_type="PURCHASE_ORDER",
                label=f"{po.po_number} ({po.quantity}x) — {po.supplier.split('(')[0].strip()}",
                status=po_stat,
                metadata={
                    "po_number": po.po_number,
                    "supplier": po.supplier,
                    "quantity": po.quantity,
                    "total_cost_cents": po.total_cost_cents,
                    "delivery_day": po.committed_delivery_day,
                },
            )
        )
        add_edge(
            po.po_id,
            po.equipment_id,
            "PURCHASE_ORDER_CONTAINS",
            status=po_stat,
            origin="purchase_orders.csv",
            ev=po.evidence,
        )

    for sub in bundle.submittals:
        po_stat = _overall_po_status(po_states.get(sub.po_id or "", []))
        sub_stat: Any = "REVALIDATION" if po_stat == "SATISFIED" else po_stat
        nodes.append(
            GraphNode(
                node_id=sub.submittal_id,
                node_type="APPROVAL",
                label=f"{sub.submittal_id} ({sub.status})",
                status=sub_stat,
                metadata={"approved_spec_version": sub.approved_spec_version},
            )
        )
        add_edge(
            sub.submittal_id,
            sub.equipment_id,
            "SUBMITTAL_APPROVES",
            status="SATISFIED" if po_stat == "SATISFIED" else po_stat,
            origin="submittal_register.csv",
            ev=sub.evidence,
        )

    for inv in bundle.inventory:
        nodes.append(
            GraphNode(
                node_id=inv.inventory_id,
                node_type="INVENTORY",
                label=f"{inv.inventory_id}: {inv.quantity_available} avail ({inv.location.split('(')[0].strip()})",
                status="UNAFFECTED",
                metadata={"equipment_id": inv.equipment_id, "quantity_available": inv.quantity_available},
            )
        )
        if inv.allocated_to_po_id:
            add_edge(
                inv.inventory_id,
                inv.allocated_to_po_id,
                "INVENTORY_ALLOCATED_TO",
                origin="inventory.csv",
                ev=inv.evidence,
            )

    for act in bundle.schedule:
        po_stat = _overall_po_status(po_states.get(act.linked_po_id or "", []))
        ntype: Any = (
            "MILESTONE" if act.is_milestone else ("DELIVERY" if act.activity_type == "DELIVERY" else "INSTALLATION")
        )
        s_res = sched_by_id[act.activity_id]
        nodes.append(
            GraphNode(
                node_id=act.activity_id,
                node_type=ntype,
                label=f"{act.name} (Day {s_res.early_start}-{s_res.early_finish})",
                status=po_stat
                if po_stat != "UNAFFECTED"
                else ("DELAYED" if any(a in affected_acts for a in act.predecessors) else "UNAFFECTED"),
                metadata={"total_float": s_res.total_float, "is_critical": s_res.is_critical},
            )
        )
        if act.linked_po_id:
            add_edge(
                act.linked_po_id,
                act.activity_id,
                "EQUIPMENT_REQUIRED_BY",
                status=po_stat,
                origin="schedule.csv",
                ev=act.evidence,
            )
        for pred in act.predecessors:
            add_edge(pred, act.activity_id, "ACTIVITY_DEPENDS_ON", origin="schedule.csv", ev=act.evidence)

    # Commitment-level summary counts
    po_overall = {po_id: _overall_po_status(st) for po_id, st in po_states.items()}
    summary = {
        "total_commitments": len(bundle.purchase_orders),
        "satisfied_commitments": sum(1 for v in po_overall.values() if v == "SATISFIED"),
        "violated_commitments": sum(1 for v in po_overall.values() if v == "VIOLATED"),
        "unresolved_commitments": sum(1 for v in po_overall.values() if v == "UNRESOLVED"),
        "total_evaluations": len(evaluations),
        "rfi_count": len(rfi_drafts),
    }

    return ImpactIntelligenceOutput(
        project_id=bundle.project_id,
        evaluations=evaluations,
        graph_nodes=nodes,
        graph_edges=edges,
        rfi_drafts=rfi_drafts,
        schedule_impact=sched_impact,
        summary=summary,
        execution_metadata={
            "agent": "Impact Intelligence",
            "evidence_gating_enabled": enable_evidence_gating,
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        },
    )
