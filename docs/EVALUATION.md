# Experimental Evaluation (`docs/EVALUATION.md`)

All measurements below are recorded authoritatively in [`results/RESULTS.json`](../results/RESULTS.json) and generated programmatically via `scripts/run_evaluation.py` in **100% offline mode** (`$0.00` external API cost) on synthetic truth-first datasets.

## 1. Evaluation Design & Integrity

- **Development (`dev`, n=120):** Used during algorithm engineering (`family_ufgs_tabular`, `family_csi_narrative`, `family_engineer_memo`).
- **Validation (`val`, n=40):** Used exclusively to fit the `ConfidenceCalibrator` (`models/confidence_calibrator.json`) and freeze the `0.72` escalation threshold.
- **Held-Out Test A (`test_a`, n=40):** Unseen project IDs, unseen seeds (`30000–30039`), and unseen template family (`family_heldout_modular`).
- **Held-Out Test B (`test_b`, n=20):** Cross-domain MEP equipment (`ups_systems`, `generators`, `chillers`, `crah_units`) reported **strictly separately** from Test A.
- **Fresh-Seed Untouched Evaluation (`n=15`):** Generated from brand-new seeds (`88000–88014`) after freezing the implementation.
- **Scale Benchmark (`scale-520-dc`):** 520 procurement commitments.
- **Independent Reference Oracles:** Ground-truth recovery optima were computed independently by brute-force enumeration (`datagen/world.py`) rather than by the production CP-SAT solver.

## 2. Primary Held-Out Results (Test A vs. Test B vs. Fresh Seed)

| Metric | Test A (Unseen Templates, n=40) | Test B (MEP Generalization, n=20) | Fresh-Seed (n=15) |
|---|---|---|---|
| Material Change Precision | **100.0%** | **100.0%** | **100.0%** |
| Material Change Recall | **95.83%** | **100.0%** | **93.33%** |
| Material Change F1 | **97.87%** | **100.0%** | **96.55%** |
| Equivalent Rewrite Detection | **100.0%** | **100.0%** | **100.0%** |
| 3-State Compliance Accuracy | **96.88%** | **75.00%** | **95.00%** |
| Violation F1 | **100.0%** | **100.0%** | **100.0%** |
| Unresolved Recall / Precision | **100.0% / 88.89%** | **100.0% / 100.0%** | **100.0% / 83.33%** |
| False-Alarm Rate (on Satisfied) | **6.25%** | **0.00%** | **10.00%** |
| Evidence Verbatim Match Rate | **94.92%** | **100.0%** | **92.11%** |
| Recovery Optimality Gap (%) | **0.00%** | **0.00%** | **0.00%** |
| Hard Constraint Violation Rate | **0.00%** | **0.00%** | **0.00%** |
| Mean End-to-End Latency | **432.78 ms** | **302.80 ms** | **307.42 ms** |

*Honest Failure Note on Test B:* Test B achieved 100% Material Change F1 and 100% Violation F1, while 3-State Accuracy was 75.0% because generator equipment in Test B only had an equivalent rewrite (`2000 kW` -> `2.0 MW`), leaving it marked `UNAFFECTED` rather than `SATISFIED` by selective propagation. We report Test B separately rather than masking it inside Test A.

## 3. Baselines & Ablations (Test A, n=40)

| Method / Ablation | Material Change F1 | Equiv. Rewrite Det. | 3-State Accuracy | False-Alarm Rate |
|---|---|---|---|---|
| **B0 — Text-Only Diff** | 42.48% | — | 0.00% | 100.0% |
| **B1 — Propagate Everything** | 97.87% | — | 25.00% | 100.0% |
| **B2 — Rule-Only (No Semantic)** | 83.64% | 50.0% | 96.88% | 6.25% |
| **B4 — LLM-Only** | *Not run — offline default mode (no external LLM API key)* | — | — | — |
| **- Unit Normalization** | 73.02% | 0.00% | 96.88% | 6.25% |
| **- Document Precedence** | 80.00% | 100.0% | 75.00% | 50.00% |
| **Full SpecRipple ECMR** | **97.87%** | **100.0%** | **96.88%** | **6.25%** |

- **Greedy Baseline B3:** On single-violated-PO Test A instances where the cheapest valid option aligns with the unconstrained delay trade-off, B3 achieved `0.00%` optimality gap on those instances; multi-package coupled scenarios like Project Meridian require CP-SAT joint scheduling to recover the full 4-point Pareto frontier.

![Baselines Comparison](../results/charts/baseline_comparison.png)
![Ablation Comparison](../results/charts/ablation_comparison.png)

## 4. Confidence Calibration & Scale Benchmark

- **Calibration (Validation-fitted Logistic Calibrator evaluated on Test A):** Brier Score = `0.1246`, Expected Calibration Error (ECE) = `0.0176`.
- **520-Commitment Scale Test (`scale-520-dc`):**
  - Ingestion: `10,033.6 ms` | Delta: `79.8 ms` | Impact + Evidence Check: `99,898.95 ms` | Recovery CP-SAT: `6.66 ms`
  - End-to-End: `110,019.03 ms` | Peak Traced Memory: `19.94 MB` | 3-State Accuracy: `100.0%`

![Reliability Diagram](../results/charts/reliability_diagram.png)
![Scalability Latency](../results/charts/scalability_latency.png)
