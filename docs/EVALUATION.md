# Experimental Evaluation (`docs/EVALUATION.md`)

All measurements below are recorded authoritatively in [`results/RESULTS.json`](../results/RESULTS.json) and generated programmatically via `scripts/run_evaluation.py` in **100% offline mode** (`$0.00` external API cost) on synthetic truth-first datasets and independent adversarial fixtures.

## 1. Evaluation Design & Integrity

- **Development (`dev`, n=120):** Used during algorithm engineering (`family_ufgs_tabular`, `family_csi_narrative`, `family_engineer_memo`).
- **Validation (`val`, n=40):** Used exclusively to fit the finding-validity `ConfidenceCalibrator` (`models/confidence_calibrator.json`) and freeze the `0.72` escalation threshold.
- **Held-Out Test A (`test_a`, n=40):** Unseen project IDs, unseen seeds (`30000–30039`), and unseen template family (`family_heldout_modular`).
- **Held-Out Test B Original (`test_b`, n=20):** Cross-domain MEP equipment (`ups_systems`, `generators`, `chillers`, `crah_units`).
- **Held-Out Test B v2 Untouched (`test_b_v2`, n=20):** Created in Phase 2 (`seeds 70000–70019`) with unseen cross-domain parameters (`thd_input`, `efficiency`, `static_pressure`, `acoustic_level`), evaluated strictly without tuning.
- **Fresh-Seed Untouched Evaluation (`n=15`):** Generated from brand-new seeds (`89000–89014`) after freezing the implementation.
- **Multi-PO Optimization Challenge Suite (`n=25`):** Coupled procurement + CPM contention instances comparing 5 solvers (`greedy_cheapest`, `greedy_min_delay`, `coordinated_heuristic`, `specripple_cpsat`, exact `brute_force`).
- **Independent Adversarial Suite (`n=4`):** Hand-authored fixtures separated from `datagen/world.py` testing unit/scoping/negative constraints/AIC-trap (`adv_01`), 1-byte tamper invalidation & fake quote detection (`adv_02`), incomplete recovery `INFEASIBLE` rejection (`adv_03`), and unseen out-of-domain safe abstention (`adv_04`).
- **Scalability Curve:** Cold-cache vs. warm `DocumentSnapshot`-cache latency across `50`, `100`, `250`, `520`, and `1,000` procurement commitments.

## 2. Primary Held-Out Results

| Metric | Test A (n=40) | Test B Orig (n=20) | Test B v2 Untouched (n=20) | Fresh-Seed (n=15) |
|---|---|---|---|---|
| Material Change Precision | **100.0%** | **100.0%** | **100.0%** | **100.0%** |
| Material Change Recall | **95.83%** | **100.0%** | **100.0%** | **95.56%** |
| Material Change F1 | **97.87%** | **100.0%** | **100.0%** | **97.73%** |
| Equivalent Rewrite Detection | **100.0%** | **100.0%** | **100.0%** | **100.0%** |
| 3-State Compliance Accuracy | **96.88%** *(CI95: 92.9%–98.7%)* | **100.0%** *(CI95: 95.4%–100%)* | **100.0%** *(CI95: 95.4%–100%)* | **96.67%** *(CI95: 88.6%–99.1%)* |
| Violation F1 | **100.0%** | **100.0%** | **100.0%** | **100.0%** |
| Unresolved Precision / Recall | **88.89% / 100.0%** | **100.0% / 100.0%** | **100.0% / 100.0%** | **88.24% / 100.0%** |
| False-Alarm Rate (on Satisfied) | **6.25%** | **0.00%** | **0.00%** | **6.67%** |
| Evidence Verbatim Match Rate | **100.0%** | **100.0%** | **100.0%** | **100.0%** |
| Recovery Optimality Gap (%) | **0.00%** | **0.00%** | **0.00%** | **0.00%** |
| Hard Constraint Violation Rate | **0.00%** | **0.00%** | **0.00%** | **0.00%** |
| Mean End-to-End Latency | **465.13 ms** | **274.77 ms** | **458.78 ms** | **1741.77 ms** |

## 3. Baselines & Ablations (Test A, n=40)

| Method / Ablation | Material Change F1 | Equiv. Rewrite Det. | 3-State Accuracy | False-Alarm Rate |
|---|---|---|---|---|
| **B0 — Text-Only Diff** | 42.48% | — | N/A *(not supported)* | N/A |
| **B1 — Propagate Everything** | 97.87% | — | 25.00% | 100.0% |
| **B2 — Rule-Only (No Semantic)** | 83.64% | 50.0% | 96.88% | 6.25% |
| **B4 — LLM-Only** | *Not run — offline default mode (no external LLM API key)* | N/A | N/A | N/A |
| **- Unit Normalization** | 73.02% | 0.00% | 96.88% | 6.25% |
| **- Document Precedence** | 80.00% | 100.0% | 75.00% | 50.00% |
| **Full SpecRipple ECMR** | **97.87%** | **100.0%** | **96.88%** | **6.25%** |

![Baselines Comparison](../results/charts/baseline_comparison.png)
![Ablation Comparison](../results/charts/ablation_comparison.png)

## 4. Multi-PO Optimization Challenge Suite (`n=25` Contention Cases)

| Solver | Feasibility Rate | Constraint Violation Rate | Mean Total Impact | Mean Opt. Gap (%) | Mean Runtime (ms) |
|---|---|---|---|---|---|
| `greedy_cheapest` | 0.0% | 100.0% | N/A | N/A | 0.02 ms |
| `greedy_min_delay` | 0.0% | 100.0% | N/A | N/A | 0.02 ms |
| `coordinated_heuristic` | 20.0% | 80.0% | $447,983 | 0.00% *(on feasible subset)* | 0.07 ms |
| `specripple_cpsat` | **100.0%** | **0.0%** | **$467,917** *(matches exact brute-force `$467,917`)* | **0.00%** | 129.46 ms |

![Optimization Challenge](../results/charts/optimization_challenge.png)

## 5. Confidence Calibration & Scale Curve (50 to 1,000 Commitments)

- **Finding-Validity Calibration (Val-fitted Logistic Calibrator evaluated on Test A):** Brier Score = `0.1748`, Expected Calibration Error (ECE) = `0.0145`.
- **Adversarial Suite:** `4/4` (`100.0%`) fixtures passed (`adv_01`, `adv_02`, `adv_03`, `adv_04`).

| Commitments | Cold Ingest | Cold Delta | Cold Impact+Verify | Cold CP-SAT | Cold Total (ms) | Warm Total (ms) | Peak Memory | 3-State Acc | Verbatim Evid. |
|---|---|---|---|---|---|---|---|---|---|
| 50 | 1184.92 | 408.07 | 322.26 | 7.75 | **1923.02 ms** | **1134.50 ms** | 2.76 MB | 100.0% | 100.0% |
| 100 | 373.94 | 798.17 | 826.89 | 7.93 | **2006.96 ms** | **286.43 ms** | 5.27 MB | 100.0% | 100.0% |
| 250 | 2438.26 | 251.27 | 2061.92 | 13.04 | **4764.52 ms** | **1842.46 ms** | 15.34 MB | 99.6% | 100.0% |
| **520** | 1799.02 | 232.12 | 3196.61 | 17.78 | **5245.55 ms** *(v1: 110,019 ms)* | **832.02 ms** *(132x vs v1)* | 26.40 MB | **100.0%** | **100.0%** |
| **1000** | 5735.21 | 351.58 | 6372.63 | 7.66 | **12467.10 ms** | **1784.49 ms** | 50.51 MB | **100.0%** | **100.0%** |

![Reliability Diagram](../results/charts/reliability_diagram.png)
![Scalability Latency](../results/charts/scalability_latency.png)
