"""Phase 3 acceptance tests for Impact Intelligence, CPM float, AIC vs SCCR, and RFIs."""

from pathlib import Path

import pytest

from specripple.agents.delta import run_delta_intelligence
from specripple.agents.impact import _overall_po_status, run_impact_intelligence
from specripple.compliance.evaluator import evaluate_requirement_against_equipment
from specripple.datagen.renderers import render_world_to_disk
from specripple.datagen.world import generate_truth_world
from specripple.ingestion.loader import ingest_project_directory
from specripple.scheduling.cpm import compute_cpm_schedule
from specripple.schemas.evidence import EvidenceItem
from specripple.schemas.procurement import EquipmentAttribute, EquipmentRecord, ScheduleActivity
from specripple.schemas.requirements import TechnicalRequirement


def test_cpm_critical_path_float_and_cycle_guard() -> None:
    acts = [
        ScheduleActivity(activity_id="A", name="Critical 1", activity_type="DELIVERY", duration_days=10),
        ScheduleActivity(activity_id="B", name="NonCrit", activity_type="DELIVERY", duration_days=4),
        ScheduleActivity(
            activity_id="C", name="Finish", activity_type="COMMISSIONING", duration_days=5, predecessors=["A", "B"]
        ),
    ]
    finish, res = compute_cpm_schedule(acts)
    assert finish == 15
    by_id = {r.activity_id: r for r in res}
    assert by_id["A"].is_critical is True
    assert by_id["A"].total_float == 0
    assert by_id["B"].is_critical is False
    assert by_id["B"].total_float == 6

    cyclic = [
        ScheduleActivity(activity_id="X", name="X", activity_type="DELIVERY", duration_days=2, predecessors=["Y"]),
        ScheduleActivity(activity_id="Y", name="Y", activity_type="DELIVERY", duration_days=2, predecessors=["X"]),
    ]
    with pytest.raises(ValueError, match="Cyclic dependency"):
        compute_cpm_schedule(cyclic)


def test_aic_not_conflated_with_sccr() -> None:
    dummy_ev = EvidenceItem(document_id="d1", filename="f.pdf", quote="q", document_hash="a" * 64)
    req_sccr = TechnicalRequirement(
        requirement_id="R1",
        parameter="short_circuit_current_rating",
        rating_semantic="assembly_sccr",
        operator=">=",
        value=65.0,
        unit="kA",
        document_id="d1",
        source_span=dummy_ev,
    )
    eq_only_aic = EquipmentRecord(
        equipment_id="EQ-AIC",
        name="Breaker-only datasheet",
        category="switchgear",
        manufacturer="Synth",
        model_number="M1",
        attributes=[
            EquipmentAttribute(
                parameter="interrupting_rating",
                rating_semantic="device_interrupting_capacity",
                value=100.0,
                unit="kA",
                source_document_id="d2",
                evidence=dummy_ev,
            )
        ],
    )
    res = evaluate_requirement_against_equipment(req_sccr, eq_only_aic)
    assert res.state == "UNRESOLVED"
    assert res.missing_reason is not None
    assert "SCCR" in res.missing_reason or "short_circuit_current_rating" in res.missing_reason


def test_impact_selective_propagation_and_rfis(tmp_path: Path) -> None:
    ds_root = tmp_path / "datasets"
    gt_root = tmp_path / "gt"
    w = generate_truth_world(
        project_id="impact-meridian",
        seed=20261206,
        split="samples",
        template_family="family_ufgs_tabular",
        domain_group="electrical",
        preset="flagship_dc",
        num_commitments=5,
    )
    render_world_to_disk(w, ds_root, gt_root)
    proj_dir = ds_root / "samples" / "impact-meridian"

    bundle, fmap = ingest_project_directory(proj_dir)
    delta = run_delta_intelligence(bundle, proj_dir)
    impact = run_impact_intelligence(bundle, delta, proj_dir, fmap)

    po_states: dict[str, list[str]] = {}
    for ev in impact.evaluations:
        assert ev.po_id is not None
        po_states.setdefault(ev.po_id, []).append(ev.compliance_state)
        assert ev.finding.evidence_validation_status == "verified_verbatim"

    overall = {po_id: _overall_po_status(st) for po_id, st in po_states.items()}
    assert overall["PO-101"] == "SATISFIED"
    assert overall["PO-102"] == "VIOLATED"
    assert overall["PO-103"] == "UNRESOLVED"
    assert overall["PO-104"] == "SATISFIED"
    assert overall["PO-105"] == "UNRESOLVED"

    # Float absorbed on PO-104 revalidation
    assert "ACT-DELIV-104" in impact.schedule_impact.float_absorbed_activities
    assert len(impact.rfi_drafts) >= 2
    assert len(impact.graph_nodes) >= 12
    assert len(impact.graph_edges) >= 12
