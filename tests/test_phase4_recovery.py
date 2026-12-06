"""Phase 4 acceptance tests: optimization feasibility, Pareto dominance, counterfactuals, and brute-force optimality."""

from pathlib import Path

from specripple.agents.delta import run_delta_intelligence
from specripple.agents.impact import run_impact_intelligence
from specripple.agents.recovery import run_recovery_intelligence
from specripple.datagen.renderers import render_world_to_disk
from specripple.datagen.world import generate_truth_world
from specripple.ingestion.loader import ingest_project_directory
from specripple.schemas.recovery import CounterfactualRequest


def test_recovery_meridian_pareto_matches_brute_force_optimum(tmp_path: Path) -> None:
    ds_root = tmp_path / "datasets"
    gt_root = tmp_path / "gt"
    w = generate_truth_world(
        project_id="rec-meridian",
        seed=20261206,
        split="samples",
        template_family="family_ufgs_tabular",
        domain_group="electrical",
        preset="flagship_dc",
        num_commitments=5,
    )
    render_world_to_disk(w, ds_root, gt_root)
    proj_dir = ds_root / "samples" / "rec-meridian"

    bundle, fmap = ingest_project_directory(proj_dir)
    delta = run_delta_intelligence(bundle, proj_dir)
    impact = run_impact_intelligence(bundle, delta, proj_dir, fmap)
    rec = run_recovery_intelligence(bundle, impact)

    assert rec.status == "OPTIMAL"
    assert rec.optimality_proven is True
    assert len(rec.pareto_frontier) >= 3

    # Verify rejected invalid/over-budget options
    rejected_ids = {r.action_id: r for r in rec.rejected_options}
    assert "OPT-WAIVER-CHEAP" in rejected_ids
    assert "UNAPPROVED_SAFETY_CRITICAL_WAIVER" in rejected_ids["OPT-WAIVER-CHEAP"].violated_constraints
    assert "OPT-BUDGET-OVER" in rejected_ids
    assert "EXCEEDS_BUDGET_CAP" in rejected_ids["OPT-BUDGET-OVER"].violated_constraints

    # Verify strict Pareto non-dominance across frontier
    for p in rec.pareto_frontier:
        assert all(p.constraint_checks.values())
        p_cost = p.direct_cost_cents + p.disruption_cost_cents
        for q in rec.pareto_frontier:
            q_cost = q.direct_cost_cents + q.disruption_cost_cents
            assert not (
                (q_cost <= p_cost and q.delay_days <= p.delay_days) and (q_cost < p_cost or q.delay_days < p.delay_days)
            )

    # Compare total impact against independent brute-force optimum from TruthWorld
    best_solver = min(p.total_impact_cents for p in rec.pareto_frontier)
    assert best_solver == w.expected_recovery["best_total_impact_cents"]


def test_counterfactual_budget_infeasibility_and_option_removal(tmp_path: Path) -> None:
    ds_root = tmp_path / "datasets"
    gt_root = tmp_path / "gt"
    w = generate_truth_world(
        project_id="rec-cf",
        seed=10005,
        split="dev",
        domain_group="electrical",
    )
    render_world_to_disk(w, ds_root, gt_root)
    proj_dir = ds_root / "dev" / "rec-cf"

    bundle, fmap = ingest_project_directory(proj_dir)
    delta = run_delta_intelligence(bundle, proj_dir)
    impact = run_impact_intelligence(bundle, delta, proj_dir, fmap)

    # Impossible budget cap -> INFEASIBLE
    cf_tight = CounterfactualRequest(project_id="rec-cf", budget_cap_cents=1_000_000)
    rec_infeas = run_recovery_intelligence(bundle, impact, counterfactual=cf_tight)
    assert rec_infeas.status == "INFEASIBLE"
    assert len(rec_infeas.infeasibility_reasons) >= 1

    # Remove cheapest option -> shifts recommended plan
    cf_disable = CounterfactualRequest(project_id="rec-cf", disabled_action_ids=["OPT-UPGRADE-OEM"])
    rec_alt = run_recovery_intelligence(bundle, impact, counterfactual=cf_disable)
    assert rec_alt.status == "OPTIMAL"
    for p in rec_alt.pareto_frontier:
        assert "OPT-UPGRADE-OEM" not in p.selected_action_ids
