"""Phase 2 acceptance tests for Delta Intelligence."""

from pathlib import Path

from specripple.agents.delta import run_delta_intelligence
from specripple.datagen.renderers import render_world_to_disk
from specripple.datagen.world import generate_truth_world
from specripple.evidence_check import verify_finding_evidence
from specripple.ingestion.loader import ingest_project_directory


def test_delta_meridian_classifications_and_evidence(tmp_path: Path) -> None:
    ds_root = tmp_path / "datasets"
    gt_root = tmp_path / "gt"
    world = generate_truth_world(
        project_id="delta-test-elec",
        seed=20261206,
        split="samples",
        template_family="family_ufgs_tabular",
        domain_group="electrical",
        preset="flagship_dc",
        num_commitments=5,
    )
    render_world_to_disk(world, ds_root, gt_root)
    proj_dir = ds_root / "samples" / "delta-test-elec"

    bundle, filepath_map = ingest_project_directory(proj_dir)
    delta = run_delta_intelligence(bundle, proj_dir)

    by_param = {c.parameter: c for c in delta.changes}
    assert by_param["nominal_voltage"].change_category == "EQUIVALENT_REWRITE"
    assert by_param["continuous_current"].change_category == "EQUIVALENT_REWRITE"
    assert by_param["short_circuit_current_rating"].change_category == "MATERIAL"
    assert by_param["short_circuit_current_rating"].material_subtype == "TIGHTENED"
    assert by_param["interrupting_rating"].change_category == "MATERIAL"
    assert by_param["interrupting_rating"].compound_group_id == "CMP-SCCR-BREAKER"
    assert by_param["power_quality_metering"].change_category == "MATERIAL"
    assert by_param["power_quality_metering"].material_subtype == "INTRODUCED"
    assert by_param["power_quality_metering"].precedence_applied == "PREC-ADD-01"

    # Verify independent evidence check passes verbatim on every cited requirement span
    for chg in delta.changes:
        status, _ = verify_finding_evidence(chg.evidence, proj_dir, filepath_map)
        assert status == "verified_verbatim"


def test_delta_heldout_template_and_conflict_ambiguity(tmp_path: Path) -> None:
    ds_root = tmp_path / "datasets"
    gt_root = tmp_path / "gt"
    # Seed that triggers conflicting addendum without precedence
    found_conflict = False
    for seed in range(30000, 30030):
        w = generate_truth_world(
            project_id=f"testa-{seed}",
            seed=seed,
            split="test_a",
            domain_group="electrical",
        )
        if any(c["change_category"] == "AMBIGUOUS" for c in w.expected_changes):
            render_world_to_disk(w, ds_root, gt_root)
            proj_dir = ds_root / "test_a" / f"testa-{seed}"
            bundle, _ = ingest_project_directory(proj_dir)
            delta = run_delta_intelligence(bundle, proj_dir)
            by_param = {c.parameter: c for c in delta.changes}
            assert by_param["short_time_withstand_rating"].change_category == "AMBIGUOUS"
            assert by_param["short_time_withstand_rating"].material_subtype == "CONFLICTING"
            assert by_param["short_circuit_current_rating"].change_category == "MATERIAL"
            assert by_param["nominal_voltage"].change_category == "EQUIVALENT_REWRITE"
            found_conflict = True
            break
    assert found_conflict
