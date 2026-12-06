"""Execute full Phase 7 evaluation, save results/RESULTS.json, and generate charts."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt

from specripple.eval.runner import run_full_evaluation
from specripple.pipeline import SpecRippleService


def _generate_charts(results: dict[str, Any], charts_dir: Path, root: Path) -> None:
    charts_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": "#4a5964", "axes.linewidth": 0.8})

    # 1. Baseline Comparison (3-State Accuracy & False Alarm Rate)
    baselines = [b for b in results["baselines"] if b.get("three_state_accuracy") is not None]
    names = [b["name"].replace(" — ", "\n") for b in baselines]
    accs = [b["three_state_accuracy"] * 100 for b in baselines]
    fars = [b["false_alarm_rate"] * 100 for b in baselines]

    x = list(range(len(names)))
    fig, ax = plt.subplots(figsize=(8.2, 4.2))
    w = 0.35
    ax.bar([i - w / 2 for i in x], accs, width=w, label="3-State Compliance Accuracy (%)", color="#34566a")
    ax.bar([i + w / 2 for i in x], fars, width=w, label="False-Alarm Rate on Satisfied (%)", color="#b5473d")
    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=8.5)
    ax.set_ylim(0, 108)
    ax.set_ylabel("Percentage (%)")
    ax.set_title("Test A Held-Out Comparison: Baselines vs. Full SpecRipple ECMR (Synthetic, n=40)")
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

    # 4. Project Meridian Pareto Frontier Chart
    svc = SpecRippleService()
    rec = svc.plan_recovery("project-meridian")
    if rec.pareto_frontier:
        delays = [p.delay_days for p in rec.pareto_frontier]
        costs = [(p.direct_cost_cents + p.disruption_cost_cents) / 1000.0 for p in rec.pareto_frontier]
        fig, ax = plt.subplots(figsize=(6.2, 4.2))
        ax.plot(delays, costs, "o-", color="#34566a", linewidth=2, markersize=8)
        for p, d, c in zip(rec.pareto_frontier, delays, costs):
            tag = f"{p.plan_id}*" if p.is_recommended else p.plan_id
            ax.annotate(tag, (d, c), textcoords="offset points", xytext=(6, 6), fontsize=8.5)
        ax.set_xlabel("Project Completion Delay (Days)")
        ax.set_ylabel("Direct + Disruption Cost ($k USD)")
        ax.set_title("Project Meridian (Synthetic) — Exact CP-SAT Pareto Recovery Frontier")
        ax.grid(linestyle="--", alpha=0.35)
        fig.tight_layout()
        fig.savefig(charts_dir / "pareto_frontier_meridian.png", dpi=180)
        plt.close(fig)

    # 5. Latency Breakdown + Scale Chart
    sc = results["scale_test"]
    stages = ["Ingest", "Delta", "Impact", "Recovery"]
    vals_ms = [sc["ingest_ms"], sc["delta_ms"], sc["impact_ms"], sc["recovery_ms"]]
    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    ax.bar(stages, vals_ms, color=["#6d7b85", "#34566a", "#a87827", "#28745b"])
    ax.set_ylabel("Latency (ms)")
    ax.set_title(f"520-Commitment Scale Benchmark Latency (Total={sc['end_to_end_ms']:.0f} ms)")
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    fig.tight_layout()
    fig.savefig(charts_dir / "scalability_latency.png", dpi=180)
    plt.close(fig)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    results = run_full_evaluation(root)

    res_dir = root / "results"
    res_dir.mkdir(parents=True, exist_ok=True)
    res_path = res_dir / "RESULTS.json"
    res_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

    _generate_charts(results, res_dir / "charts", root)

    # Clean temporary fresh-seed directory after recording metrics
    fresh_tmp = root / "benchmarks" / "fresh_seed_tmp"
    if fresh_tmp.exists():
        shutil.rmtree(fresh_tmp, ignore_errors=True)

    print("Evaluation complete ->", res_path)
    print("Test A:", json.dumps(results["test_a_metrics"], indent=2))
    print("Test B:", json.dumps(results["test_b_metrics"], indent=2))
    print("Fresh Seed:", json.dumps(results["fresh_seed_metrics"], indent=2))
    print("Calibration:", json.dumps(results["calibration"], indent=2))
    print("Scale 520:", json.dumps(results["scale_test"], indent=2))


if __name__ == "__main__":
    main()
