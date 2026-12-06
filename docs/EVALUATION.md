# Experimental Evaluation (`docs/EVALUATION.md`)

All measurements below are recorded authoritatively in [`results/RESULTS.json`](../results/RESULTS.json) (`implementation_version: "0.3.0"`) and generated programmatically via `scripts/run_evaluation.py` in **100% offline mode** (`$0.00` external API cost) on synthetic truth-first datasets and independent adversarial fixtures.

## 1. Evaluation Integrity & Split Separation

- **Development (`dev`, n=120):** Algorithm engineering (`family_ufgs_tabular`, `family_csi_narrative`, `family_engineer_memo`).
- **Validation (`val`, n=40):** Used exclusively to fit both the finding-level `ConfidenceCalibrator` (`models/confidence_calibrator.json`) and the commitment-level `ConfidenceCalibrator` (`comm_calibrator`), plus freeze the `0.72` escalation threshold.
- **Regression Test A (`test_a`, n=40):** Previously inspected unseen-template split (`seeds 30000–30039`, `family_heldout_modular`). Explicitly classified as a **regression set** after error inspection.
- **Test B Original (`test_b`, n=20) & Untouched Test B v2 (`test_b_v2`, n=20):** Cross-domain MEP splits (`ups_systems`, `generators`, `chillers`, `crah_units`; `test_b_v2` tests unseen `thd_input`, `efficiency`, `static_pressure`, `acoustic_level`).
- **Final Frozen Untouched Evaluation (`n=40`):** Brand-new mixed electrical (`25`) + MEP (`15`) suite (`seeds 95000–95039`) generated strictly **after freezing code** using word-wrapped PDF clauses.
- **Independent Reference Oracles:** Expected recovery optima computed independently via exhaustive enumeration (`datagen/world.py` / `opt_challenge.py`), never by the production CP-SAT solver. Ground-truth directories are completely excluded from runtime inference.

## 2. Primary Held-Out, Regression & Cross-Domain Results

| Metric | Final Frozen (`n=40`, Untouched) | Test B v2 (`n=20`, Untouched) | Test B Orig (`n=20`) | Regression Test A (`n=40`) |
|---|---|---|---|---|
| **Material Change F1** *(P / R)* | **99.04%** *(100% / 98.1%)* | **100.0%** *(100% / 100%)* | **100.0%** *(100% / 100%)* | **97.87%** *(100% / 95.8%)* |
| **Requirement Extraction Acc** | **100.0%** | **100.0%** | **100.0%** | **100.0%** |
| **Equivalent Rewrite Detection** | **100.0%** | **100.0%** | **100.0%** | **100.0%** |
| **3-State Compliance Accuracy** *(CI95)* | **98.75%** *(95.6%–99.7%)* | **100.0%** *(95.4%–100%)* | **100.0%** *(95.4%–100%)* | **96.88%** *(92.9%–98.7%)* |
| **Violation F1** | **100.0%** | **100.0%** | **100.0%** | **100.0%** |
| **Unresolved Precision / Recall** | **95.24% / 100.0%** | **100.0% / 100.0%** | **100.0% / 100.0%** | **88.89% / 100.0%** |
| **False-Alarm Rate (on Satisfied)** | **2.50%** | **0.00%** | **0.00%** | **6.25%** |
| **False-Compliance Rate (on Violated/Unres.)** | **0.00%** | **0.00%** | **0.00%** | **0.00%** |
| **Escalation Coverage (on Unresolved)** | **100.0%** | **100.0%** | **100.0%** | **100.0%** |
| **Evidence Verbatim Match Rate** | **100.0%** (`391/391`) | **100.0%** (`120/120`) | **100.0%** (`80/80`) | **100.0%** (`535/535`) |
| **Recovery Optimality Gap (%)** | **0.00%** | **0.00%** | **0.00%** | **0.00%** |
| **Hard Constraint Violation Rate** | **0.00%** | **0.00%** | **0.00%** | **0.00%** |
| **Mean Latency** | **182.88 ms** | **143.62 ms** | **157.30 ms** | **208.72 ms** |

*Note on Test A Abstentions:* All 5 remaining discrepancies in Test A (`testa-elec-001`, `020`, `022`, `029`, `031`) stem from `world.py` clearing all `precedence_rules` in conflicting-addendum scenarios (`precedence_rules.json == []`). SpecRipple conservatively flags the conflicting addendum vs. base revision on metering as `AMBIGUOUS` / `UNRESOLVED` (`0.00%` false compliance), prioritizing safety over forced guessing.

## 3. Baselines & Ablations (Regression Test A, `n=40`)

| Method / Ablation | Material Change F1 | Equiv. Rewrite Det. | 3-State Accuracy | False-Alarm Rate |
|---|---|---|---|---|
| **B0 — Text-Only Diff** | 42.48% | — | N/A *(classifier not supported)* | N/A |
| **B1 — Propagate Everything** | 97.87% | — | 25.00% | 100.0% |
| **B2 — Rule-Only (No Semantic)** | 83.64% | 50.0% | 96.88% | 6.25% |
| **B4 — LLM-Only** | *Not run — offline default mode (no external API key)* | N/A | N/A | N/A |
| **- Unit Normalization** | 73.02% | 0.00% | 96.88% | 6.25% |
| **- Document Precedence** | 80.00% | 100.0% | 75.00% | 50.00% |
| **SpecRipple Full ECMR** | **97.87%** | **100.0%** | **96.88%** | **6.25%** |

![Baselines Comparison](../results/charts/baseline_comparison.png)
![Ablation Comparison](../results/charts/ablation_comparison.png)

## 4. Confidence Calibration Analysis (Phase 1 vs. Phase 2 vs. Final)

- **Why Raw Finding Brier Shifted (`0.1246` -> `0.1748`):** In Phase 1, `295` findings were evaluated (`EQUIVALENT_REWRITE` skipped). Evaluating `EQUIVALENT_REWRITE` in Phase 2 added `240` findings (`total = 535`), where valid `SATISFIED` parameter checks (`nominal_voltage`, `continuous_current`) on overall-`UNRESOLVED` POs were scored against the PO-level `gt_state = UNRESOLVED` target inside `cal_samples` (falsely scoring valid findings as `0`, raising bin error and finding Brier to `0.1748`, finding ECE = `0.0145`).
- **Comparable Commitment-Level Target (`commitment_calibration`, `n=160` POs in Test A):** Fitting a dedicated PO-commitment logistic calibrator strictly on `val` (`n=160` POs) and predicting PO decision accuracy on `test_a` (`n=160` POs) yields:
  - **Brier Score:** `0.0228` | **ECE:** `0.0001` (`[0.8, 1.0]` bin: `count=160`, `mean_confidence=0.9687`, `empirical_accuracy=0.9688`).
- Both raw finding-level (`cal_samples`: `[30, 465, 40]` across `[0.4–0.6, 0.6–0.8, 0.8–1.0]`) and commitment-level calibration are retained transparently in `RESULTS.json`.

![Reliability Diagram](../results/charts/reliability_diagram.png)

## 5. Optimization Benchmarks: Mixed Portfolio (`n=30`) & Contention Stress Test (`n=25`)

| Suite & Solver | Feasible Cases Acc / Rate | Infeasible Rejection Rate | Opt. Gap (Feasible Only) | Mean Runtime |
|---|---|---|---|---|
| **Mixed Portfolio (`n=30`: 6 simple, 18 coupled, 6 infeasible)** | | | | |
| `greedy_cheapest` | 25.0% *(optimal on simple cases)* | 100.0% | 0.00% *(on 6 feasible)* | 0.03 ms |
| `greedy_min_delay` | 25.0% | 100.0% | 0.00% *(on 6 feasible)* | 0.03 ms |
| `coordinated_heuristic` | 41.67% | 100.0% | 0.00% *(on 10 feasible)* | 0.04 ms |
| `specripple_cpsat` | **100.0%** *(24/24)* | **100.0%** *(6/6)* | **0.00%** | 36.16 ms |
| **Contention Stress Test (`n=25` Shared Inv/Crew/CPM)** | | | | |
| `greedy_cheapest` / `greedy_min_delay` | 0.0% | — | N/A *(no feasible solution)* | 0.03 ms |
| `coordinated_heuristic` | 20.0% | — | 0.00% *(on 5 feasible)* | 0.07 ms |
| `specripple_cpsat` | **100.0%** *(25/25)* | — | **0.00%** | 58.16 ms |

![Optimization Challenge](../results/charts/optimization_challenge.png)

## 6. Independent Adversarial Suite (`8/8` Passed) & Cold/Warm Scalability Curve

- **Adversarial Fixtures (`adversarial.py`, `8/8` passed):** `adv_01` (unit/negative/scoping/AIC-vs-SCCR), `adv_02` (1-byte tamper & fake quote), `adv_03` (`INFEASIBLE` incomplete catalog), `adv_04` (unseen param safe abstention), `adv_05` (30-cycle vs 3-cycle qualifier mismatch `UNRESOLVED`), `adv_06` (multi-line wrapped negative/ceiling clauses), `adv_07` (conflicting addenda without precedence `AMBIGUOUS`), `adv_08` (partial recovery + safety waiver rejection `CONDITIONAL_PARTIAL_RECOVERY`).
- **Scalability (`DocumentSnapshot` Store):**

| Commitments | Cold Total (ms) | Warm Total (ms) | Peak Traced Heap (Python) | 3-State Acc | Verbatim Evid. |
|---|---|---|---|---|---|
| 50 | 810.55 ms | 307.28 ms | 2.78 MB | 100.0% | 100.0% |
| 100 | 1,071.38 ms | 383.94 ms | 5.33 MB | 100.0% | 100.0% |
| 250 | 3,504.08 ms | 570.18 ms | 15.55 MB | 99.6% | 100.0% |
| **520** *(v1: 110,019 ms)* | **2,536.92 ms** *(43.4x)* | **355.15 ms** *(309.8x)* | 26.61 MB | **100.0%** | **100.0%** |
| **1,000** | **3,906.14 ms** | **590.83 ms** | 51.07 MB | **100.0%** | **100.0%** |

![Scalability Latency](../results/charts/scalability_latency.png)
