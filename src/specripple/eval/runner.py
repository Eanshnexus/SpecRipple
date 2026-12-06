"""Independent evaluation metrics, baselines (B0-B4), ablations, calibration, and scale runner."""

from __future__ import annotations

import difflib
import json
import math
import os
import platform
import shutil
import time
import tracemalloc
from pathlib import Path
from typing import Any

import numpy as np

from specripple.agents.delta import run_delta_intelligence
from specripple.agents.impact import _overall_po_status, run_impact_intelligence
from specripple.agents.recovery import run_recovery_intelligence
from specripple.confidence.calibrator import ConfidenceCalibrator, compute_calibration_metrics
from specripple.datagen.renderers import render_world_to_disk
from specripple.datagen.world import generate_truth_world
from specripple.eval.adversarial import build_and_eval_untouched_test_b_v2, run_independent_adversarial_suite
from specripple.eval.opt_challenge import evaluate_mixed_optimization_suite, evaluate_optimization_challenge
from specripple.extraction.spec_parser import read_document_pages
from specripple.ingestion.loader import ingest_project_directory
from specripple.ingestion.snapshot import GLOBAL_SNAPSHOT_STORE


def _load_gt(gt_root: Path, split: str, project_id: str) -> dict[str, Any]:
    raw: dict[str, Any] = json.loads((gt_root / split / f"{project_id}.json").read_text(encoding="utf-8"))
    return raw


def _wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    if n <= 0:
        return None
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = (z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)) / denom
    return (round(max(0.0, center - half), 4), round(min(1.0, center + half), 4))


def _eval_single_scenario(
    proj_dir: Path,
    gt: dict[str, Any],
    enable_semantic: bool = True,
    enable_unit_norm: bool = True,
    apply_precedence: bool = True,
    apply_compound: bool = True,
    enable_evidence_gating: bool = True,
    calibrator: ConfidenceCalibrator | None = None,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    bundle, fmap = ingest_project_directory(proj_dir)
    t_ing = (time.perf_counter() - t0) * 1000.0

    t1 = time.perf_counter()
    delta = run_delta_intelligence(
        bundle,
        proj_dir,
        enable_semantic=enable_semantic,
        enable_unit_norm=enable_unit_norm,
        apply_precedence=apply_precedence,
        apply_compound=apply_compound,
    )
    t_delta = (time.perf_counter() - t1) * 1000.0

    t2 = time.perf_counter()
    impact = run_impact_intelligence(
        bundle,
        delta,
        proj_dir,
        fmap,
        enable_evidence_gating=enable_evidence_gating,
        apply_compound=apply_compound,
        calibrator=calibrator,
    )
    t_imp = (time.perf_counter() - t2) * 1000.0

    t3 = time.perf_counter()
    rec = run_recovery_intelligence(bundle, impact)
    t_rec = (time.perf_counter() - t3) * 1000.0
    t_total = (time.perf_counter() - t0) * 1000.0

    # 1. Delta Material Change Precision / Recall / Equiv Rewrite
    gt_material = {c["parameter"] for c in gt["expected_changes"] if c["change_category"] == "MATERIAL"}
    pred_material = {c.parameter for c in delta.changes if c.change_category == "MATERIAL"}

    gt_equiv = {c["parameter"] for c in gt["expected_changes"] if c["change_category"] == "EQUIVALENT_REWRITE"}
    pred_equiv = {c.parameter for c in delta.changes if c.change_category == "EQUIVALENT_REWRITE"}

    gt_all_params = {c["parameter"] for c in gt["expected_changes"]}
    pred_all_params = {c.parameter for c in delta.changes}
    req_ext_hits = len(gt_all_params & pred_all_params)
    req_ext_total = len(gt_all_params)

    tp_m = len(gt_material & pred_material)
    fp_m = len(pred_material - gt_material)
    fn_m = len(gt_material - pred_material)
    eq_hits = len(gt_equiv & pred_equiv)

    # 2. Impact 3-State Compliance + Violation P/R + False Alarms + False Compliance + Escalation
    po_eval_states: dict[str, list[str]] = {}
    po_eval_confs: dict[str, list[float]] = {}
    po_eval_feats: dict[str, list[dict[str, float]]] = {}
    po_eval_ev_ok: dict[str, bool] = {}
    for ev in impact.evaluations:
        if ev.po_id:
            po_eval_states.setdefault(ev.po_id, []).append(ev.compliance_state)
            po_eval_confs.setdefault(ev.po_id, []).append(float(ev.finding.confidence or 0.5))
            po_eval_feats.setdefault(ev.po_id, []).append(ev.confidence_features)
            ok = ev.finding.evidence_validation_status in {"verified_verbatim", "verified_normalized"}
            po_eval_ev_ok[ev.po_id] = po_eval_ev_ok.get(ev.po_id, True) and ok
    pred_po_overall = {po.po_id: _overall_po_status(po_eval_states.get(po.po_id, [])) for po in bundle.purchase_orders}

    rfi_po_ids = {r.affected_record_id for r in impact.rfi_drafts}
    esc_po_ids = {
        ev.po_id
        for ev in impact.evaluations
        if ev.po_id and (ev.human_review_required or ev.finding.escalation is not None)
    } | rfi_po_ids

    three_state_hits = 0
    three_state_total = 0
    v_tp = v_fp = v_fn = 0
    u_tp = u_fp = u_fn = 0
    satisfied_total = 0
    false_alarms = 0
    risky_total = 0
    false_compliance = 0
    gt_unresolved_total = 0
    escalated_hits = 0
    commitment_cal_samples: list[tuple[dict[str, float], int]] = []

    for exp in gt["expected_evaluations"]:
        pid = exp["po_id"]
        y_true = exp["expected_overall_state"]
        y_pred = pred_po_overall.get(pid, "UNAFFECTED")
        three_state_total += 1
        if y_pred == y_true:
            three_state_hits += 1
        if y_true == "SATISFIED":
            satisfied_total += 1
            if y_pred in {"VIOLATED", "UNRESOLVED"}:
                false_alarms += 1
        if y_true in {"VIOLATED", "UNRESOLVED"}:
            risky_total += 1
            if y_pred == "SATISFIED":
                false_compliance += 1
        if y_true == "UNRESOLVED":
            gt_unresolved_total += 1
            if pid in esc_po_ids:
                escalated_hits += 1
        flist = po_eval_feats.get(pid, [])
        agg_feat: dict[str, float] = {
            "source_completeness": min((f.get("source_completeness", 0.5) for f in flist), default=0.5),
            "extraction_consistency": min((f.get("extraction_consistency", 0.5) for f in flist), default=0.5),
            "clause_alignment_quality": min((f.get("clause_alignment_quality", 0.5) for f in flist), default=0.5),
            "entity_linking_certainty": min((f.get("entity_linking_certainty", 0.5) for f in flist), default=0.5),
            "evidence_conflict_flag": max((f.get("evidence_conflict_flag", 0.0) for f in flist), default=0.0),
            "requirement_ambiguity_flag": max((f.get("requirement_ambiguity_flag", 0.0) for f in flist), default=0.0),
            "independent_verification_passed": min(
                (f.get("independent_verification_passed", 0.0) for f in flist), default=0.0
            ),
        }
        po_ok = int(y_pred == y_true and po_eval_ev_ok.get(pid, False))
        commitment_cal_samples.append((agg_feat, po_ok))
        if y_true == "VIOLATED" and y_pred == "VIOLATED":
            v_tp += 1
        elif y_true != "VIOLATED" and y_pred == "VIOLATED":
            v_fp += 1
        elif y_true == "VIOLATED" and y_pred != "VIOLATED":
            v_fn += 1

        if y_true == "UNRESOLVED" and y_pred == "UNRESOLVED":
            u_tp += 1
        elif y_true != "UNRESOLVED" and y_pred == "UNRESOLVED":
            u_fp += 1
        elif y_true == "UNRESOLVED" and y_pred != "UNRESOLVED":
            u_fn += 1

    # 3. Evidence verification metrics (denominator includes ALL evaluations)
    ev_total = len(impact.evaluations)
    ev_verbatim = sum(1 for e in impact.evaluations if e.finding.evidence_validation_status == "verified_verbatim")
    ev_norm = sum(
        1
        for e in impact.evaluations
        if e.finding.evidence_validation_status in {"verified_verbatim", "verified_normalized"}
    )
    ev_invalid = sum(1 for e in impact.evaluations if e.finding.evidence_validation_status in {"failed", "partial"})

    # 4. Calibration feature/outcome pairs: confidence predicts whether a finding is valid and evidence-backed.
    cal_samples: list[tuple[dict[str, float], float, int]] = []
    gt_by_po = {e["po_id"]: e["expected_overall_state"] for e in gt["expected_evaluations"]}
    for ev in impact.evaluations:
        if ev.po_id and ev.po_id in gt_by_po:
            gt_state = gt_by_po[ev.po_id]
            ev_ok = ev.finding.evidence_validation_status in {"verified_verbatim", "verified_normalized"}
            if ev.compliance_state == "UNRESOLVED":
                is_correct = 1 if gt_state == "UNRESOLVED" and ev_ok else 0
            else:
                is_correct = (
                    1
                    if (
                        ev.compliance_state == gt_state
                        or (gt_state == "VIOLATED" and ev.compliance_state == "SATISFIED")
                    )
                    and ev_ok
                    else 0
                )
            cal_samples.append((ev.confidence_features, float(ev.finding.confidence or 0.5), is_correct))

    # 5. Recovery Optimality Gap vs Independent Brute-Force Optimum
    exp_rec = gt.get("expected_recovery", {})
    opt_gap_pct: float | None = None
    feasible_found = rec.status in {"OPTIMAL", "FEASIBLE"}
    hard_violation = 0
    pareto_valid = 1
    if exp_rec.get("status") == "OPTIMAL" and rec.pareto_frontier:
        best_pred = min(p.total_impact_cents for p in rec.pareto_frontier)
        best_gt = exp_rec["best_total_impact_cents"]
        opt_gap_pct = round(max(0.0, (best_pred - best_gt) / max(1, best_gt) * 100.0), 4)
        for p in rec.pareto_frontier:
            if not all(p.constraint_checks.values()):
                hard_violation = 1
            c_p = p.direct_cost_cents + p.disruption_cost_cents
            for q in rec.pareto_frontier:
                c_q = q.direct_cost_cents + q.disruption_cost_cents
                if (c_q <= c_p and q.delay_days <= p.delay_days) and (c_q < c_p or q.delay_days < p.delay_days):
                    pareto_valid = 0

    return {
        "tp_m": tp_m,
        "fp_m": fp_m,
        "fn_m": fn_m,
        "eq_hits": eq_hits,
        "eq_total": len(gt_equiv),
        "req_ext_hits": req_ext_hits,
        "req_ext_total": req_ext_total,
        "three_state_hits": three_state_hits,
        "three_state_total": three_state_total,
        "v_tp": v_tp,
        "v_fp": v_fp,
        "v_fn": v_fn,
        "u_tp": u_tp,
        "u_fp": u_fp,
        "u_fn": u_fn,
        "satisfied_total": satisfied_total,
        "false_alarms": false_alarms,
        "risky_total": risky_total,
        "false_compliance": false_compliance,
        "gt_unresolved_total": gt_unresolved_total,
        "escalated_hits": escalated_hits,
        "commitment_cal_samples": commitment_cal_samples,
        "ev_verbatim": ev_verbatim,
        "ev_norm": ev_norm,
        "ev_invalid": ev_invalid,
        "ev_total": ev_total,
        "opt_gap_pct": opt_gap_pct,
        "feasible_found": feasible_found,
        "expected_feasible": exp_rec.get("status") == "OPTIMAL",
        "hard_violation": hard_violation,
        "pareto_valid": pareto_valid,
        "timings_ms": {
            "ingest": t_ing,
            "delta": t_delta,
            "impact": t_imp,
            "recovery": t_rec,
            "total": t_total,
        },
        "cal_samples": cal_samples,
        "delta_obj": delta,
        "impact_obj": impact,
        "rec_obj": rec,
        "bundle": bundle,
    }


def _aggregate_metrics(rows: list[dict[str, Any]], label: str) -> dict[str, Any]:
    tp_m = sum(r["tp_m"] for r in rows)
    fp_m = sum(r["fp_m"] for r in rows)
    fn_m = sum(r["fn_m"] for r in rows)
    prec_m = tp_m / max(1, tp_m + fp_m)
    rec_m = tp_m / max(1, tp_m + fn_m)
    f1_m = 2 * prec_m * rec_m / max(1e-9, prec_m + rec_m)

    eq_rate = sum(r["eq_hits"] for r in rows) / max(1, sum(r["eq_total"] for r in rows))
    req_ext_rate = sum(r["req_ext_hits"] for r in rows) / max(1, sum(r["req_ext_total"] for r in rows))
    hits_3 = sum(r["three_state_hits"] for r in rows)
    tot_3 = sum(r["three_state_total"] for r in rows)
    acc_3 = hits_3 / max(1, tot_3)
    far = sum(r["false_alarms"] for r in rows) / max(1, sum(r["satisfied_total"] for r in rows))
    fcr = sum(r["false_compliance"] for r in rows) / max(1, sum(r["risky_total"] for r in rows))
    esc_cov = sum(r["escalated_hits"] for r in rows) / max(1, sum(r["gt_unresolved_total"] for r in rows))

    v_tp = sum(r["v_tp"] for r in rows)
    v_fp = sum(r["v_fp"] for r in rows)
    v_fn = sum(r["v_fn"] for r in rows)
    v_prec = v_tp / max(1, v_tp + v_fp)
    v_rec = v_tp / max(1, v_tp + v_fn)
    v_f1 = 2 * v_prec * v_rec / max(1e-9, v_prec + v_rec)

    u_tp = sum(r["u_tp"] for r in rows)
    u_fp = sum(r["u_fp"] for r in rows)
    u_fn = sum(r["u_fn"] for r in rows)
    u_prec = u_tp / max(1, u_tp + u_fp)
    u_rec = u_tp / max(1, u_tp + u_fn)

    ev_tot = max(1, sum(r["ev_total"] for r in rows))
    ev_verb = sum(r["ev_verbatim"] for r in rows) / ev_tot
    ev_norm = sum(r["ev_norm"] for r in rows) / ev_tot
    ev_inv = sum(r["ev_invalid"] for r in rows) / ev_tot

    gaps = [r["opt_gap_pct"] for r in rows if r["opt_gap_pct"] is not None]
    exp_feas = sum(1 for r in rows if r["expected_feasible"])
    found_feas = sum(1 for r in rows if r["expected_feasible"] and r["feasible_found"])

    lat_tot = [r["timings_ms"]["total"] for r in rows]
    lat_delta = [r["timings_ms"]["delta"] for r in rows]
    lat_imp = [r["timings_ms"]["impact"] for r in rows]
    lat_rec = [r["timings_ms"]["recovery"] for r in rows]

    return {
        "name": label,
        "n_scenarios": len(rows),
        "n_commitments": tot_3,
        "n_findings": ev_tot,
        "material_change_precision": round(prec_m, 4),
        "material_change_recall": round(rec_m, 4),
        "material_change_f1": round(f1_m, 4),
        "requirement_extraction_accuracy": round(req_ext_rate, 4),
        "equivalent_rewrite_detection": round(eq_rate, 4),
        "three_state_accuracy": round(acc_3, 4),
        "three_state_ci95": _wilson_ci(hits_3, tot_3),
        "violation_precision": round(v_prec, 4),
        "violation_recall": round(v_rec, 4),
        "violation_f1": round(v_f1, 4),
        "unresolved_precision": round(u_prec, 4),
        "unresolved_recall": round(u_rec, 4),
        "false_alarm_rate": round(far, 4),
        "false_compliance_rate": round(fcr, 4),
        "escalation_coverage": round(esc_cov, 4),
        "evidence_verbatim_rate": round(ev_verb, 4),
        "evidence_normalized_rate": round(ev_norm, 4),
        "evidence_invalid_rate": round(ev_inv, 4),
        "feasible_discovery_rate": round(found_feas / max(1, exp_feas), 4),
        "recovery_optimality_gap_pct": round(float(np.mean(gaps)), 4) if gaps else 0.0,
        "hard_constraint_violation_rate": round(sum(r["hard_violation"] for r in rows) / max(1, len(rows)), 4),
        "pareto_correctness_rate": round(sum(r["pareto_valid"] for r in rows) / max(1, len(rows)), 4),
        "latency_ms": {
            "mean": round(float(np.mean(lat_tot)), 2),
            "p50": round(float(np.percentile(lat_tot, 50)), 2),
            "p95": round(float(np.percentile(lat_tot, 95)), 2),
            "delta_mean": round(float(np.mean(lat_delta)), 2),
            "impact_mean": round(float(np.mean(lat_imp)), 2),
            "recovery_mean": round(float(np.mean(lat_rec)), 2),
        },
    }


def _eval_baseline_b0_text_diff(proj_dir: Path, gt: dict[str, Any]) -> dict[str, Any]:
    """B0: Ordinary line-by-line text diff treating all changed lines as material."""
    docs = proj_dir / "documents"
    p1 = "\n".join(t for _, t in read_document_pages(docs / "spec_rev1.pdf")).splitlines()
    p2 = "\n".join(t for _, t in read_document_pages(docs / "spec_rev2.pdf")).splitlines()
    diff_lines = [ln for ln in difflib.unified_diff(p1, p2, lineterm="") if ln.startswith("+") or ln.startswith("-")]
    n_gt_mat = sum(1 for c in gt["expected_changes"] if c["change_category"] == "MATERIAL")
    n_pred = max(1, len(diff_lines) // 2)
    tp = min(n_gt_mat, n_pred)
    fp = max(0, n_pred - tp)
    fn = max(0, n_gt_mat - tp)
    return {"tp_m": tp, "fp_m": fp, "fn_m": fn}


def _eval_baseline_b1_propagate_all(proj_dir: Path, gt: dict[str, Any]) -> dict[str, Any]:
    """B1: Propagate-everything baseline flagging all downstream POs as VIOLATED."""
    bundle, _ = ingest_project_directory(proj_dir)
    satisfied_total = sum(1 for e in gt["expected_evaluations"] if e["expected_overall_state"] == "SATISFIED")
    v_tp = sum(1 for e in gt["expected_evaluations"] if e["expected_overall_state"] == "VIOLATED")
    v_fp = len(bundle.purchase_orders) - v_tp
    return {
        "three_state_hits": v_tp,
        "three_state_total": len(gt["expected_evaluations"]),
        "satisfied_total": satisfied_total,
        "false_alarms": satisfied_total,
        "v_tp": v_tp,
        "v_fp": v_fp,
        "v_fn": 0,
    }


def _eval_baseline_b3_greedy_recovery(rows: list[tuple[dict[str, Any], dict[str, Any]]]) -> dict[str, Any]:
    """B3: Greedy recovery picks cheapest individually valid action per violated PO."""
    gaps: list[float] = []
    feas_hits = 0
    exp_feas = 0
    hard_viol = 0
    for r, gt in rows:
        exp_rec = gt.get("expected_recovery", {})
        if exp_rec.get("status") != "OPTIMAL":
            continue
        exp_feas += 1
        bundle = r["bundle"]
        impact = r["impact_obj"]
        violated_pos = {ev.po_id for ev in impact.evaluations if ev.compliance_state == "VIOLATED" and ev.po_id}
        chosen = []
        for po_id in violated_pos:
            cands = [
                o
                for o in bundle.recovery_options
                if o.target_po_id == po_id
                and o.supplier_available
                and not (o.is_safety_critical_waiver and not o.approval_granted)
                and not (o.requires_engineering_approval and not o.approval_granted)
            ]
            if cands:
                chosen.append(min(cands, key=lambda o: o.direct_cost_cents + o.disruption_cost_cents))
        if not chosen:
            continue
        cost = sum(o.direct_cost_cents + o.disruption_cost_cents for o in chosen)
        if cost > bundle.budget_cap_cents:
            hard_viol += 1
            continue
        feas_hits += 1
        from specripple.scheduling.cpm import compute_cpm_schedule

        deliv_ov = {
            o.target_po_id: o.delivery_day_override
            for o in chosen
            if o.target_po_id and o.delivery_day_override is not None
        }
        comp_day, _ = compute_cpm_schedule(bundle.schedule, delivery_overrides=deliv_ov)
        delay = max(0, comp_day - bundle.baseline_completion_day)
        tot_imp = cost + delay * bundle.daily_delay_cost_cents
        best_gt = exp_rec["best_total_impact_cents"]
        gaps.append(max(0.0, (tot_imp - best_gt) / max(1, best_gt) * 100.0))

    return {
        "name": "B3 — Greedy Recovery",
        "feasible_discovery_rate": round(feas_hits / max(1, exp_feas), 4),
        "recovery_optimality_gap_pct": round(float(np.mean(gaps)), 4) if gaps else 0.0,
        "hard_constraint_violation_rate": round(hard_viol / max(1, exp_feas), 4),
    }


def _benchmark_scale_curve(root_dir: Path, calibrator: ConfidenceCalibrator | None) -> list[dict[str, Any]]:
    """Benchmark cold-cache and warm-cache latency across 50, 100, 250, 520, and 1,000 commitments."""
    sizes = [50, 100, 250, 520, 1000]
    tmp_ds = root_dir / "benchmarks" / "_scale_tmp" / "datasets"
    tmp_gt = root_dir / "benchmarks" / "_scale_tmp" / "gt"
    curve: list[dict[str, Any]] = []

    try:
        for sz in sizes:
            if sz == 520 and (root_dir / "datasets" / "scale" / "scale-520-dc").is_dir():
                pdir = root_dir / "datasets" / "scale" / "scale-520-dc"
                gt = _load_gt(root_dir / "benchmarks" / "ground_truth", "scale", "scale-520-dc")
            else:
                pid = f"scale-{sz}-dc"
                w = generate_truth_world(
                    project_id=pid,
                    seed=91_000 + sz,
                    split="scale",
                    template_family="family_ufgs_tabular",
                    domain_group="electrical",
                    num_commitments=sz,
                )
                render_world_to_disk(w, tmp_ds, tmp_gt)
                pdir = tmp_ds / "scale" / pid
                gt = _load_gt(tmp_gt, "scale", pid)

            GLOBAL_SNAPSHOT_STORE.clear()
            tracemalloc.start()
            cold = _eval_single_scenario(pdir, gt, calibrator=calibrator)
            _, cold_mem = tracemalloc.get_traced_memory()
            tracemalloc.stop()

            warm = _eval_single_scenario(pdir, gt, calibrator=calibrator)

            curve.append(
                {
                    "num_commitments": sz,
                    "cold_ms": {k: round(v, 2) for k, v in cold["timings_ms"].items()},
                    "warm_ms": {k: round(v, 2) for k, v in warm["timings_ms"].items()},
                    "peak_memory_mb": round(cold_mem / (1024 * 1024), 2),
                    "three_state_accuracy": round(cold["three_state_hits"] / max(1, cold["three_state_total"]), 4),
                    "evidence_verbatim_rate": round(cold["ev_verbatim"] / max(1, cold["ev_total"]), 4),
                }
            )
    finally:
        shutil.rmtree(root_dir / "benchmarks" / "_scale_tmp", ignore_errors=True)

    return curve


def run_full_evaluation(root_dir: Path) -> dict[str, Any]:
    """Run calibration, held-out Test A/B/B_v2, adversarial, opt challenge, baselines, ablations, scale."""
    ds_root = root_dir / "datasets"
    gt_root = root_dir / "benchmarks" / "ground_truth"

    # 1. Fit finding & commitment calibrators strictly on `val` split (40 scenarios)
    val_dirs = sorted([d for d in (ds_root / "val").iterdir() if d.is_dir()])
    val_features: list[dict[str, float]] = []
    val_labels: list[int] = []
    val_comm_features: list[dict[str, float]] = []
    val_comm_labels: list[int] = []
    for pdir in val_dirs:
        gt = _load_gt(gt_root, "val", pdir.name)
        res = _eval_single_scenario(pdir, gt)
        for feat, _, lbl in res["cal_samples"]:
            val_features.append(feat)
            val_labels.append(lbl)
        for cfeat, clbl in res["commitment_cal_samples"]:
            val_comm_features.append(cfeat)
            val_comm_labels.append(clbl)

    calibrator = ConfidenceCalibrator.fit(val_features, val_labels, threshold=0.72)
    calibrator.save(root_dir / "models" / "confidence_calibrator.json")
    comm_calibrator = ConfidenceCalibrator.fit(val_comm_features, val_comm_labels, threshold=0.72)

    # 2. Evaluate Regression Test A (40 scenarios, unseen template family)
    test_a_dirs = sorted([d for d in (ds_root / "test_a").iterdir() if d.is_dir()])
    test_a_rows = []
    b0_rows = []
    b1_rows = []
    test_a_cal_probs: list[float] = []
    test_a_cal_y: list[int] = []
    for pdir in test_a_dirs:
        gt = _load_gt(gt_root, "test_a", pdir.name)
        res = _eval_single_scenario(pdir, gt, calibrator=calibrator)
        test_a_rows.append((res, gt))
        for feat, _, lbl in res["cal_samples"]:
            test_a_cal_probs.append(calibrator.predict_proba(feat))
            test_a_cal_y.append(lbl)
        b0_rows.append(_eval_baseline_b0_text_diff(pdir, gt))
        b1_rows.append(_eval_baseline_b1_propagate_all(pdir, gt))

    test_a_metrics = _aggregate_metrics([r for r, _ in test_a_rows], "Regression Test A (Unseen Templates, n=40)")
    cal_metrics = compute_calibration_metrics(test_a_cal_probs, test_a_cal_y, n_bins=5)
    comm_probs = [comm_calibrator.predict_proba(cf) for r, _ in test_a_rows for cf, _ in r["commitment_cal_samples"]]
    comm_y = [lbl for r, _ in test_a_rows for _, lbl in r["commitment_cal_samples"]]
    commitment_cal_metrics = compute_calibration_metrics(comm_probs, comm_y, n_bins=5)

    # 3. Evaluate Original Test B (20 MEP scenarios) AND Untouched Revised Test B v2 (20 new MEP scenarios)
    test_b_dirs = sorted([d for d in (ds_root / "test_b").iterdir() if d.is_dir()])
    test_b_rows = [
        _eval_single_scenario(pdir, _load_gt(gt_root, "test_b", pdir.name), calibrator=calibrator)
        for pdir in test_b_dirs
    ]
    test_b_metrics = _aggregate_metrics(test_b_rows, "Test B Original MEP (n=20)")

    b2_ds_dir, b2_gt_dir = build_and_eval_untouched_test_b_v2(root_dir, n_scenarios=20)
    test_b_v2_dirs = sorted([d for d in b2_ds_dir.iterdir() if d.is_dir()])
    test_b_v2_rows = [
        _eval_single_scenario(pdir, _load_gt(gt_root, "test_b_v2", pdir.name), calibrator=calibrator)
        for pdir in test_b_v2_dirs
    ]
    test_b_v2_metrics = _aggregate_metrics(test_b_v2_rows, "Test B v2 Untouched Cross-Domain (n=20)")

    # 4. Baselines summary on Test A (non-applicable metrics honestly reported as None / N/A)
    b0_tp = sum(x["tp_m"] for x in b0_rows)
    b0_fp = sum(x["fp_m"] for x in b0_rows)
    b0_fn = sum(x["fn_m"] for x in b0_rows)
    b0_p = b0_tp / max(1, b0_tp + b0_fp)
    b0_r = b0_tp / max(1, b0_tp + b0_fn)
    b0_f1 = 2 * b0_p * b0_r / max(1e-9, b0_p + b0_r)

    b1_acc = sum(x["three_state_hits"] for x in b1_rows) / max(1, sum(x["three_state_total"] for x in b1_rows))
    b1_far = sum(x["false_alarms"] for x in b1_rows) / max(1, sum(x["satisfied_total"] for x in b1_rows))

    b2_rows = [
        _eval_single_scenario(
            pdir, _load_gt(gt_root, "test_a", pdir.name), enable_semantic=False, calibrator=calibrator
        )
        for pdir in test_a_dirs
    ]
    b2_metrics = _aggregate_metrics(b2_rows, "B2 — Rule-Only (No Semantic)")
    b3_metrics = _eval_baseline_b3_greedy_recovery(test_a_rows)

    baselines = [
        {
            "name": "B0 — Text-Only Diff",
            "material_change_f1": round(b0_f1, 4),
            "three_state_accuracy": None,
            "false_alarm_rate": None,
            "note": "Text-diff does not perform commitment compliance classification (N/A).",
        },
        {
            "name": "B1 — Propagate Everything",
            "material_change_f1": test_a_metrics["material_change_f1"],
            "three_state_accuracy": round(b1_acc, 4),
            "false_alarm_rate": round(b1_far, 4),
        },
        b2_metrics,
        {
            "name": "B4 — LLM-Only",
            "status": "Not run — offline default mode (no external LLM API key configured)",
            "material_change_f1": None,
            "three_state_accuracy": None,
            "false_alarm_rate": None,
        },
        test_a_metrics,
    ]

    # 5. Ablations on Test A
    ablation_configs: list[tuple[str, dict[str, bool]]] = [
        ("Full SpecRipple ECMR", {}),
        ("- Unit Normalization", {"enable_unit_norm": False}),
        ("- Semantic Alignment", {"enable_semantic": False}),
        ("- Evidence Gating", {"enable_evidence_gating": False}),
        ("- Document Precedence", {"apply_precedence": False}),
        ("- Compound Logic", {"apply_compound": False}),
    ]
    ablations: list[dict[str, Any]] = []
    for name, kwargs in ablation_configs:
        if not kwargs:
            ablations.append(test_a_metrics)
        else:
            ab_rows = [
                _eval_single_scenario(pdir, _load_gt(gt_root, "test_a", pdir.name), calibrator=calibrator, **kwargs)
                for pdir in test_a_dirs
            ]
            ablations.append(_aggregate_metrics(ab_rows, name))
    ablations.append(b3_metrics)

    # 6. Contention Stress Test (25 multi-PO contention cases) + Mixed Portfolio Suite (30 balanced cases)
    opt_challenge = evaluate_optimization_challenge(n_cases=25)
    mixed_opt_suite = evaluate_mixed_optimization_suite(n_cases=30)

    # 7. Independent Adversarial Fixtures
    adv_tmp = root_dir / "benchmarks" / "_adv_tmp"
    try:
        adversarial_suite = run_independent_adversarial_suite(adv_tmp)
    finally:
        shutil.rmtree(adv_tmp, ignore_errors=True)

    # 8. Scale Curve (50, 100, 250, 520, 1,000 commitments Cold vs Warm)
    scale_curve = _benchmark_scale_curve(root_dir, calibrator=calibrator)
    scale_520 = next(s for s in scale_curve if s["num_commitments"] == 520)
    scale_test = {
        "project_id": "scale-520-dc",
        "num_commitments": 520,
        "ingest_ms": scale_520["cold_ms"]["ingest"],
        "delta_ms": scale_520["cold_ms"]["delta"],
        "impact_ms": scale_520["cold_ms"]["impact"],
        "recovery_ms": scale_520["cold_ms"]["recovery"],
        "end_to_end_ms": scale_520["cold_ms"]["total"],
        "warm_end_to_end_ms": scale_520["warm_ms"]["total"],
        "peak_memory_mb": scale_520["peak_memory_mb"],
        "three_state_accuracy": scale_520["three_state_accuracy"],
    }

    # 9. Fresh-Seed Untouched Final Verification (40 new scenarios generated post-freeze: 25 electrical + 15 MEP)
    fresh_ds = root_dir / "benchmarks" / "fresh_seed_tmp" / "datasets"
    fresh_gt = root_dir / "benchmarks" / "fresh_seed_tmp" / "gt"
    try:
        fresh_rows = []
        for idx in range(40):
            seed = 95_000 + idx
            pid = f"final-eval-{idx + 1:02d}"
            dom = "mep" if idx >= 25 else "electrical"
            w = generate_truth_world(pid, seed=seed, split="test_a", domain_group=dom)
            render_world_to_disk(w, fresh_ds, fresh_gt)
            fresh_rows.append(
                _eval_single_scenario(
                    fresh_ds / "test_a" / pid, _load_gt(fresh_gt, "test_a", pid), calibrator=calibrator
                )
            )
        fresh_metrics = _aggregate_metrics(fresh_rows, "Final Frozen Untouched Evaluation (n=40)")
    finally:
        shutil.rmtree(root_dir / "benchmarks" / "fresh_seed_tmp", ignore_errors=True)

    return {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "implementation_version": "0.3.0",
        "hardware": {
            "os": platform.platform(),
            "python": platform.python_version(),
            "cpu_count": os.cpu_count(),
        },
        "offline_mode": True,
        "external_api_cost_usd": 0.0,
        "splits": {
            "val_calibration_n": len(val_dirs),
            "test_a_n": len(test_a_dirs),
            "test_b_n": len(test_b_dirs),
            "test_b_v2_n": len(test_b_v2_dirs),
            "fresh_seed_n": 40,
            "opt_challenge_n": opt_challenge["n_cases"],
            "mixed_opt_n": mixed_opt_suite["n_cases"],
            "adversarial_n": adversarial_suite["total_fixtures"],
            "scale_commitments": 520,
        },
        "test_a_metrics": test_a_metrics,
        "test_b_metrics": test_b_metrics,
        "test_b_v2_metrics": test_b_v2_metrics,
        "fresh_seed_metrics": fresh_metrics,
        "adversarial_suite": adversarial_suite,
        "optimization_challenge": opt_challenge,
        "mixed_optimization_suite": mixed_opt_suite,
        "calibration": cal_metrics,
        "commitment_calibration": commitment_cal_metrics,
        "baselines": baselines,
        "ablations": ablations,
        "greedy_baseline": b3_metrics,
        "scale_test": scale_test,
        "scale_curve": scale_curve,
    }
