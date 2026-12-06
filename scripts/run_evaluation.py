"""Execute full Phase 2 hardened evaluation, save results/RESULTS.json, and generate charts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt

from specripple.eval.runner import run_full_evaluation
from specripple.pipeline import SpecRippleService
from specripple.schemas.money import cents_to_k_usd


def _generate_charts(results: dict[str, Any], charts_dir: Path) -> None:
    charts_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": "#4a5964", "axes.linewidth": 0.8})

    # 1. Baseline Comparison (3-State Accuracy & False Alarm Rate — excludes N/A B0/B4)
    baselines = [b for b in results["baselines"] if b.get("three_state_accuracy") is not None]
    names = [b["name"].replace(" — ", "\n") for b in baselines]
    accs = [b["three_state_accuracy"] * 100 for b in baselines]
    fars = [b["false_alarm_rate"] * 100 for b in baselines]

    x = list(range(len(names)))
    fig, ax = plt.subplots(figsize=(8.0, 4.2))
    w = 0.35
    ax.bar([i - w / 2 for i in x], accs, width=w, label="3-State Compliance Accuracy (%)", color="#34566a")
    ax.bar([i + w / 2 for i in x], fars, width=w, label="False-Alarm Rate on Satisfied (%)", color="#b5473d")
    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=8.5)
    ax.set_ylim(0, 108)
    ax.set_ylabel("Percentage (%)")
    ax.set_title("Test A Held-Out Comparison: Compliance Accuracy vs. False Alarms (Synthetic, n=40)")
    ax.legend(frameon=False)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    fig.tight_layout()
    fig.savefig(charts_dir / "baseline_comparison.png", dpi=180)
    plt.close(fig)

    # 2. Ablation Studies
    abls = [a for a in results["ablations"] if "three_state_accuracy" in a]
    anames = [a["name"] for a in abls]
    a_acc = [a["three_state_accuracy"] * 100 for a in abls]
    a_f1 = [a["material_change_f1"] * 100 for a in abls]

    fig, ax = plt.subplots(figsize=(8.5, 4.3))
    y_pos = list(range(len(anames)))
    ax.barh([i - 0.18 for i in y_pos], a_acc, height=0.35, label="3-State Accuracy (%)", color="#28745b")
    ax.barh([i + 0.18 for i in y_pos], a_f1, height=0.35, label="Material Change F1 (%)", color="#34566a")
    ax.set_yticks(y_pos)
    ax.set_yticklabels(anames, fontsize=8.5)
    ax.set_xlim(0, 108)
    ax.set_xlabel("Percentage (%)")
    ax.set_title("Ablation Study on Held-Out Test A (Synthetic, n=40)")
    ax.legend(frameon=False)
    ax.grid(axis="x", linestyle="--", alpha=0.35)
    fig.tight_layout()
    fig.savefig(charts_dir / "ablation_comparison.png", dpi=180)
    plt.close(fig)

    # 3. Calibration Reliability Diagram
    bins = results.get("calibration", {}).get("bins", [])
    if bins:
        confs = [b["mean_confidence"] for b in bins]
        emps = [b["empirical_accuracy"] for b in bins]
        fig, ax = plt.subplots(figsize=(5.4, 4.4))
        ax.plot([0, 1], [0, 1], "--", color="#6d7b85", label="Perfect Calibration")
        ax.plot(confs, emps, "o-", color="#28745b", linewidth=2, label="SpecRipple (Logistic Cal.)")
        ax.set_xlabel("Predicted Confidence")
        ax.set_ylabel("Empirical Accuracy")
        ax.set_title(
            f"Reliability Diagram (Test A ECE={results['calibration']['ece']}, "
            f"Brier={results['calibration']['brier_score']})"
        )
        ax.set_xlim(0, 1.02)
        ax.set_ylim(0, 1.05)
        ax.legend(frameon=False)
        ax.grid(linestyle="--", alpha=0.35)
        fig.tight_layout()
        fig.savefig(charts_dir / "reliability_diagram.png", dpi=180)
        plt.close(fig)

    # 4. Project Meridian Pareto Frontier Chart (FIXED: cents_to_k_usd = cents / 100_000!)
    svc = SpecRippleService()
    rec = svc.plan_recovery("project-meridian")
    if rec.pareto_frontier:
        delays = [p.delay_days for p in rec.pareto_frontier]
        costs = [cents_to_k_usd(p.direct_cost_cents + p.disruption_cost_cents) for p in rec.pareto_frontier]
        fig, ax = plt.subplots(figsize=(6.4, 4.2))
        ax.plot(delays, costs, "o-", color="#34566a", linewidth=2, markersize=8)
        for p, d, c in zip(rec.pareto_frontier, delays, costs):
            tag = f"{p.plan_id}* (${c:.0f}k)" if p.is_recommended else f"{p.plan_id} (${c:.0f}k)"
            ax.annotate(tag, (d, c), textcoords="offset points", xytext=(6, 6), fontsize=8.5)
        ax.set_xlabel("Project Completion Delay (Days)")
        ax.set_ylabel("Direct + Disruption Cost ($k USD)")
        ax.set_title("Project Meridian (Synthetic) — Exact CP-SAT Pareto Recovery Frontier")
        ax.set_ylim(0, max(costs) * 1.18)
        ax.grid(linestyle="--", alpha=0.35)
        fig.tight_layout()
        fig.savefig(charts_dir / "pareto_frontier_meridian.png", dpi=180)
        plt.close(fig)

    # 5. Scale Curve (Cold vs Warm across 50..1,000 commitments)
    curve = results.get("scale_curve", [])
    if curve:
        sizes = [c["num_commitments"] for c in curve]
        cold_ms = [c["cold_ms"]["total"] for c in curve]
        warm_ms = [c["warm_ms"]["total"] for c in curve]
        fig, ax = plt.subplots(figsize=(6.8, 4.2))
        ax.plot(sizes, cold_ms, "o-", color="#34566a", linewidth=2, label="Cold Cache (ms)")
        ax.plot(sizes, warm_ms, "s--", color="#28745b", linewidth=2, label="Warm Snapshot Cache (ms)")
        ax.set_xlabel("Procurement Commitments (POs)")
        ax.set_ylabel("End-to-End Latency (ms)")
        ax.set_title("Scalability Benchmark: 50 to 1,000 Commitments (Cold vs. Warm)")
        ax.legend(frameon=False)
        ax.grid(linestyle="--", alpha=0.35)
        fig.tight_layout()
        fig.savefig(charts_dir / "scalability_latency.png", dpi=180)
        plt.close(fig)

    # 6. Optimization Challenge Suite (5-solver Feasibility & Optimality Gap)
    solvers = results.get("optimization_challenge", {}).get("solvers", [])
    if solvers:
        snames = [s["name"].replace("_", "\n") for s in solvers]
        sfeas = [s["feasibility_rate"] * 100 for s in solvers]
        sgaps = [s["mean_optimality_gap_pct"] if s["mean_optimality_gap_pct"] is not None else 0.0 for s in solvers]
        fig, ax1 = plt.subplots(figsize=(7.4, 4.2))
        xx = list(range(len(snames)))
        ax1.bar([i - 0.18 for i in xx], sfeas, width=0.35, color="#28745b", label="Feasibility Rate (%)")
        ax1.bar([i + 0.18 for i in xx], sgaps, width=0.35, color="#b5473d", label="Mean Opt. Gap (%)")
        ax1.set_xticks(xx)
        ax1.set_xticklabels(snames, fontsize=8.5)
        ax1.set_ylabel("Percentage (%)")
        ax1.set_title("Multi-PO Contention Stress Test (n=25 Coupled Instances)")
        ax1.legend(frameon=False)
        ax1.grid(axis="y", linestyle="--", alpha=0.35)
        fig.tight_layout()
        fig.savefig(charts_dir / "optimization_challenge.png", dpi=180)
        plt.close(fig)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    results = run_full_evaluation(root)

    res_dir = root / "results"
    res_dir.mkdir(parents=True, exist_ok=True)
    res_path = res_dir / "RESULTS.json"
    res_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

    _generate_charts(results, res_dir / "charts")

    print("Evaluation complete ->", res_path)
    print("Test A:", json.dumps(results["test_a_metrics"], indent=2))
    print("Test B Original:", json.dumps(results["test_b_metrics"], indent=2))
    print("Test B v2 Untouched:", json.dumps(results["test_b_v2_metrics"], indent=2))
    print("Adversarial:", json.dumps(results["adversarial_suite"], indent=2))
    print("Opt Challenge (Contention):", json.dumps(results["optimization_challenge"], indent=2))
    print("Mixed Opt Suite:", json.dumps(results["mixed_optimization_suite"], indent=2))
    print("Commitment Calibration:", json.dumps(results["commitment_calibration"], indent=2))
    print("Scale Curve:", json.dumps(results["scale_curve"], indent=2))


if __name__ == "__main__":
    main()
