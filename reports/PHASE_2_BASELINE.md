# Phase 2 Verified Baseline Report (`reports/PHASE_2_BASELINE.md`)

**Date:** 2026-12-06  
**Baseline Git Commit:** `9f9f745` (`v0.1.0-phase1-baseline`)  
**Preserved Artifacts:** `results/RESULTS_v1_baseline.json`, `results/charts_v1_baseline/`

## 1. Baseline Verification Commands & Outcomes

| Check | Command | Observed Result |
|---|---|---|
| Hardcoding Audit | `.\.venv\Scripts\python.exe scripts\audit_hardcoding.py` | **PASSED** (`0` violations in production backend & frontend) |
| Non-Browser Test Suite | `.\.venv\Scripts\python.exe -m pytest --ignore=tests/test_phase6_browser_e2e.py -q` | **24 passed** in 55.59s |
| Playwright E2E Browser Test | `.\.venv\Scripts\python.exe -m pytest tests/test_phase6_browser_e2e.py -v` | **1 passed** in 9.47s (verified at `9f9f745`) |
| Amber MCP Simulator | `.\.venv\Scripts\python.exe scripts\amber_simulator.py project-meridian` | **PASSED** — 8 tools discovered, live stdio Delta → Impact → Recovery |

## 2. Verification of Previously Reported Claims (`RESULTS_v1_baseline.json`)

| Metric | Claimed Value | Verified Value in `RESULTS_v1_baseline.json` | Verification Status |
|---|---|---|---|
| Test A Material Change F1 (`n=40`) | 97.87% | `0.9787` (P=`1.0`, R=`0.9583`) | **Verified** |
| Test A 3-State Compliance Accuracy | 96.88% | `0.9688` (FAR=`0.0625`) | **Verified** |
| Test B Accuracy (`n=20`) | 75.0% | `0.7500` (20/80 generator POs marked `UNAFFECTED`) | **Verified — Defect Diagnosed** |
| Violation F1 (Test A & Test B) | 100% | `1.0000` (P=`1.0`, R=`1.0`) | **Verified** |
| Evidence Verbatim-Match Rate (Test A) | 94.92% | `0.9492` (280/295; 15 `partial` due to `AMBIGUOUS` span bug) | **Verified — Defect Diagnosed** |
| Mean Test A Latency | ~433 ms | `432.78 ms` (`p50=417.25 ms`, `p95=541.91 ms`) | **Verified** |
| Scale Benchmark (520 POs) | ~110 s | `110,019.03 ms` (`impact=99,898.95 ms`, `ingest=10,033.6 ms`) | **Verified — Bottleneck Diagnosed** |
| Recovery Optimality Gap | 0% | `0.00%` (both CP-SAT and Greedy B3 on simple instances) | **Verified — Challenge Suite Needed** |
| Total Passing Tests | 25 | 24 unit/integration + 1 Playwright E2E = 25 | **Verified** |

## 3. Defects & Limitations Identified in Baseline

1. **Financial Axis Scaling Defect (Pareto Chart):** `scripts/run_evaluation.py` divided `cents` by `1000.0` instead of `100_000.0` when plotting `$k USD`, causing `$250k` to appear as `25,000` on `pareto_frontier_meridian.png` (and Slide 9 of v1 deck) while the React UI showed `$250,000`.
2. **Scale Bottleneck (`99.9s` in `impact` for 520 POs):** `evidence_check.py` reopened `datasheets.pdf` and recomputed SHA-256 on disk for every single `EvidenceItem` (`1,560+` file opens) rather than building an immutable content-verified `DocumentSnapshot`.
3. **`AMBIGUOUS` Evidence Verification Mismatch (`15/295` Test A failures):** `impact.py` passed `[req.value, obs_val]` positionally to `verify_finding_evidence`, comparing `req.value` (`65 kA`) against `orig.source_span` (`50 kA`).
4. **Test B 75% Accuracy (`20/80` errors):** Generator POs affected only by `EQUIVALENT_REWRITE` (`2000 kW` → `2.0 MW`) were skipped by `relevant_changes`, yielding `UNAFFECTED` instead of verifying `SATISFIED` (`affected=False`).
5. **Over-broad UI Escalation Badge & Calibration Target:** `App.tsx` displayed `RFI / REVIEW` whenever `human_review_required` (`escalate || reval_req`) was true, conflating administrative submittal revalidation with missing technical evidence RFIs.
6. **Non-Applicable Baseline Metrics & Trivial Recovery Comparison:** `B0 — Text-Only Diff` was scored `0.0` compliance accuracy instead of `N/A`; `B3 — Greedy Recovery` matched CP-SAT (`0%` gap) because `dev/val/test_a` lacked multi-PO shared-resource contention.
7. **Silent Short Demo Video:** `SpecRipple_Demo_Walkthrough.mp4` was ~30s and silent without narration or Decision Certificate export.
