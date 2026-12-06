# SpecRipple Final Technical & Calibration Audit (`reports/FINAL_AUDIT.md`)

**Date:** 2026-12-06 | **Release:** `v0.3.0` | **Baseline Refs:** `9f9f745` (`v0.1.0-phase1-baseline`), `29837ba` (`v0.2.0-phase2-checkpoint`)

## 1. Phase 2 Claims Verified Against Code & Disk

| Claim / Artifact | Verification Outcome | Resolution |
|---|---|---|
| `31/31` Phase 2 tests | **Verified** | Expanded to **34** (`33` non-browser + `1` expanded Playwright E2E) covering wrapped PDFs, mixed optimization, and live `/api/mcp/tools` |
| `Focused Path` in Ripple Graph | **Defect Found & Fixed** | Phase 2 BFS included `"SPEC-REV-LATEST"`, flooding `26/27` nodes; fixed directional trace isolates `10/27` causal nodes around `PO-2026-1002` |
| `Agent Console` tool inventory | **Defect Found & Fixed** | Phase 2 UI hardcoded 7 tools; added `GET /api/mcp/tools` introspecting live `specripple.mcp_server` (**all 9 tools**) |
| Wrapped multi-line PDF clauses | **Defect Found & Fixed** | `datagen/renderers.py` clipped lines at `115` chars & `spec_parser.py` read line-by-line; upgraded to `textwrap` wrapping + multi-line verbatim span merging |
| Remaining Test A (`96.88%`) & Final Frozen (`98.75%`) abstentions | **Verified Defensible** | In scenarios where `world.py` clears `precedence_rules.json` to `[]`, SpecRipple properly flags conflicting addendum/base metering as `AMBIGUOUS` (`0.0%` false compliance) |

## 2. Confidence Calibration Comparison (`Phase 1` -> `Phase 2` -> `Final v0.3.0`)

- **Why Phase 2 Finding Brier (`0.1748`) differed from Phase 1 (`0.1246`):** Phase 1 evaluated `295` findings (skipping `EQUIVALENT_REWRITE`), whereas Phase 2 added `240` `EQUIVALENT_REWRITE` findings (`535` total). Because `cal_samples` scored an individual `SATISFIED` finding against the PO's overall `expected_overall_state`, valid voltage/ampacity checks on `PO-103`/`PO-105` (`UNRESOLVED` due to missing SCCR) were marked `0`, distorting finding-level calibration.
- **v0.3.0 Resolution (`commitment_calibration`):** Added a dedicated PO-level logistic `ConfidenceCalibrator` fitted on `val` commitments (`n=160`) and evaluated on `test_a` commitments (`n=160`) targeting true commitment correctness (`y_pred == y_true` and verified evidence): **`Brier = 0.0228`**, **`ECE = 0.0001`** (`mean_conf = 0.9687`, `empirical_acc = 0.9688`).
- In the UI (`Overview` + `Benchmark Lab`), decision confidence is explicitly distinguished from compliance status and administrative `REVALIDATE (ADMIN)`.

## 3. Fairness Audit on Optimization & Scalability

- **Optimization Suites:** Retained the 25-case **Contention Stress Test** (`100%` CP-SAT vs `0%` greedy) and added a **30-case Mixed Portfolio** (`6` simple greedy-optimal cases, `18` coupled contention/crew/budget cases, `6` genuinely infeasible cases). Greedy achieves `100%` optimality on simple cases (`25%` overall feasible subset), while CP-SAT achieves **`100.0%` feasibility**, **`100.0%` infeasible rejection**, and **`0.00%` optimality gap** across all `30` cases. Optimality gaps are never reported as `0%` for infeasible solutions.
- **Memory Measurement Disclosure:** Reported memory (`26.61 MB` at `520` POs; `51.07 MB` at `1,000` POs) is traced Python heap (`tracemalloc.get_traced_memory()`), not OS total RSS including shared native libraries.
