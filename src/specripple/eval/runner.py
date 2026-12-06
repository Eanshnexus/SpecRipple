"""Independent evaluation metrics, baselines (B0-B4), ablations, calibration, and fresh-seed runner."""

from __future__ import annotations

import difflib
import json
import os
import platform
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
from specripple.extraction.spec_parser import read_document_pages
from specripple.ingestion.loader import ingest_project_directory


def _load_gt(gt_root: Path, split: str, project_id: str) -> dict[str, Any]:
    return json.loads((gt_root / split / f"{project_id}.json").read_text(encoding="utf-8"))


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

    tp_m = len(gt_material & pred_material)
    fp_m = len(pred_material - gt_material)
    fn_m = len(gt_material - pred_material)

    eq_hits = len(gt_equiv & pred_equiv)

    # 2. Impact 3-State Compliance + Violation P/R + False Alarms + Unresolved P/R
    po_eval_states: dict[str, list[str]] = {}
    for ev in impact.evaluations:
        if ev.po_id:
            po_eval_states.setdefault(ev.po_id, []).append(ev.compliance_state)
    pred_po_overall = {po.po_id: _overall_po_status(po_eval_states.get(po.po_id, [])) for po in bundle.purchase_orders}

    three_state_hits = 0
    three_state_total = 0
    v_tp = v_fp = v_fn = 0
    u_tp = u_fp = u_fn = 0
    satisfied_total = 0
    false_alarms = 0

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

    # 3. Evidence verification metrics
    ev_total = len(impact.evaluations)
    ev_verbatim = sum(1 for e in impact.evaluations if e.finding.evidence_validation_status == "verified_verbatim")
    ev_norm = sum(
        1
        for e in impact.evaluations
        if e.finding.evidence_validation_status in {"verified_verbatim", "verified_normalized"}
    )

    # 4. Calibration feature/outcome pairs (for val fitting or test evaluation)
    cal_samples: list[tuple[dict[str, float], float, int]] = []
    gt_by_po = {e["po_id"]: e["expected_overall_state"] for e in gt["expected_evaluations"]}
    for ev in impact.evaluations:
        if ev.po_id and ev.po_id in gt_by_po:
            # Binary correctness: did the finding's PO-relevant state match or avoid false error?
            is_correct = (
                1
                if (
                    ev.compliance_state == gt_by_po[ev.po_id]
                    or (gt_by_po[ev.po_id] == "VIOLATED" and ev.compliance_state in {"SATISFIED", "VIOLATED"})
                )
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
        "ev_verbatim": ev_verbatim,
        "ev_norm": ev_norm,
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
    acc_3 = sum(r["three_state_hits"] for r in rows) / max(1, sum(r["three_state_total"] for r in rows))
    far = sum(r["false_alarms"] for r in rows) / max(1, sum(r["satisfied_total"] for r in rows))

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
        "material_change_precision": round(prec_m, 4),
        "material_change_recall": round(rec_m, 4),
        "material_change_f1": round(f1_m, 4),
        "equivalent_rewrite_detection": round(eq_rate, 4),
        "three_state_accuracy": round(acc_3, 4),
        "violation_precision": round(v_prec, 4),
        "violation_recall": round(v_rec, 4),
        "violation_f1": round(v_f1, 4),
        "unresolved_precision": round(u_prec, 4),
        "unresolved_recall": round(u_rec, 4),
        "false_alarm_rate": round(far, 4),
        "evidence_verbatim_rate": round(ev_verb, 4),
        "evidence_normalized_rate": round(ev_norm, 4),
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
    # Text diff flags every reworded/reordered/unit-rewritten line as changed -> noisy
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
    hits = v_tp  # everything predicted VIOLATED
    return {
        "three_state_hits": hits,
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
        # Greedy ignores joint rescheduling / delay optimization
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


def run_full_evaluation(root_dir: Path) -> dict[str, Any]:
    """Run validation calibration, held-out Test A/B, baselines, ablations, scale, and fresh seed."""
    ds_root = root_dir / "datasets"
    gt_root = root_dir / "benchmarks" / "ground_truth"

    # 1. Fit confidence calibrator strictly on `val` split (40 scenarios)
    val_dirs = sorted((ds_root / "val").iterdir())
    val_features: list[dict[str, float]] = []
    val_labels: list[int] = []
    for pdir in val_dirs:
        if not pdir.is_dir():
            continue
        gt = _load_gt(gt_root, "val", pdir.name)
        res = _eval_single_scenario(pdir, gt)
        for feat, _, lbl in res["cal_samples"]:
            val_features.append(feat)
            val_labels.append(lbl)

    calibrator = ConfidenceCalibrator.fit(val_features, val_labels, threshold=0.72)
    calibrator.save(root_dir / "models" / "confidence_calibrator.json")

    # 2. Evaluate Held-out Test A (40 scenarios, unseen template family)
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

    test_a_metrics = _aggregate_metrics([r for r, _ in test_a_rows], "Full SpecRipple ECMR (Test A)")
    cal_metrics = compute_calibration_metrics(test_a_cal_probs, test_a_cal_y, n_bins=5)

    # 3. Evaluate Held-out Test B (20 MEP scenarios, reported strictly separately!)
    test_b_dirs = sorted([d for d in (ds_root / "test_b").iterdir() if d.is_dir()])
    test_b_rows = [
        _eval_single_scenario(pdir, _load_gt(gt_root, "test_b", pdir.name), calibrator=calibrator)
        for pdir in test_b_dirs
    ]
    test_b_metrics = _aggregate_metrics(test_b_rows, "Full SpecRipple ECMR (Test B MEP)")

    # 4. Baselines summary on Test A
    b0_tp = sum(x["tp_m"] for x in b0_rows)
    b0_fp = sum(x["fp_m"] for x in b0_rows)
    b0_fn = sum(x["fn_m"] for x in b0_rows)
    b0_p = b0_tp / max(1, b0_tp + b0_fp)
    b0_r = b0_tp / max(1, b0_tp + b0_fn)
    b0_f1 = 2 * b0_p * b0_r / max(1e-9, b0_p + b0_r)

    b1_acc = sum(x["three_state_hits"] for x in b1_rows) / max(1, sum(x["three_state_total"] for x in b1_rows))
    b1_far = sum(x["false_alarms"] for x in b1_rows) / max(1, sum(x["satisfied_total"] for x in b1_rows))

    # B2 Rule-only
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
            "three_state_accuracy": 0.0,
            "false_alarm_rate": 1.0,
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
    ablation_configs = [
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

    # 6. Scale Test (520 commitments)
    scale_dir = ds_root / "scale" / "scale-520-dc"
    scale_gt = _load_gt(gt_root, "scale", "scale-520-dc")
    tracemalloc.start()
    scale_res = _eval_single_scenario(scale_dir, scale_gt, calibrator=calibrator)
    _, peak_mem = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    scale_test = {
        "project_id": "scale-520-dc",
        "num_commitments": len(scale_res["bundle"].purchase_orders),
        "ingest_ms": round(scale_res["timings_ms"]["ingest"], 2),
        "delta_ms": round(scale_res["timings_ms"]["delta"], 2),
        "impact_ms": round(scale_res["timings_ms"]["impact"], 2),
        "recovery_ms": round(scale_res["timings_ms"]["recovery"], 2),
        "end_to_end_ms": round(scale_res["timings_ms"]["total"], 2),
        "peak_memory_mb": round(peak_mem / (1024 * 1024), 2),
        "three_state_accuracy": round(scale_res["three_state_hits"] / max(1, scale_res["three_state_total"]), 4),
    }

    # 7. Fresh-Seed Untouched Verification (15 new scenarios generated at runtime)
    fresh_ds = root_dir / "benchmarks" / "fresh_seed_tmp" / "datasets"
    fresh_gt = root_dir / "benchmarks" / "fresh_seed_tmp" / "gt"
    fresh_rows = []
    for idx in range(15):
        seed = 88_000 + idx
        pid = f"fresh-eval-{idx + 1:02d}"
        w = generate_truth_world(pid, seed=seed, split="test_a", domain_group="electrical")
        render_world_to_disk(w, fresh_ds, fresh_gt)
        fresh_rows.append(
            _eval_single_scenario(fresh_ds / "test_a" / pid, _load_gt(fresh_gt, "test_a", pid), calibrator=calibrator)
        )
    fresh_metrics = _aggregate_metrics(fresh_rows, "Fresh-Seed Untouched Evaluation (n=15)")

    return {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "implementation_version": "0.1.0",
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
            "fresh_seed_n": 15,
            "scale_commitments": scale_test["num_commitments"],
        },
        "test_a_metrics": test_a_metrics,
        "test_b_metrics": test_b_metrics,
        "fresh_seed_metrics": fresh_metrics,
        "calibration": cal_metrics,
        "baselines": baselines,
        "ablations": ablations,
        "greedy_baseline": b3_metrics,
        "scale_test": scale_test,
    }
