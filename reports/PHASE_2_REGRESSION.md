# SpecRipple Phase 2 Regression & Hardening Comparison (`reports/PHASE_2_REGRESSION.md`)

Comparing preserved v1 Phase 1 baseline ([`results/RESULTS_v1_baseline.json`](../results/RESULTS_v1_baseline.json), commit `9f9f745` / tag `v0.1.0-phase1-baseline`) against the frozen Phase 2 candidate ([`results/RESULTS.json`](../results/RESULTS.json)).

## Before-vs-After Metric Comparison

| Metric / Capability | Phase 1 Baseline (`v0.1.0`) | Phase 2 Frozen (`v0.2.0`) | Delta / Cause |
|---|---|---|---|
| **Test A Material Change F1 (n=40)** | 97.87% | **97.87%** | Preserved (0 regression) |
| **Test A 3-State Accuracy (n=40)** | 96.88% | **96.88%** *(CI95: 92.89%–98.66%)* | Preserved + Wilson 95% CI added |
| **Test A Violation F1 (n=40)** | 100.0% | **100.0%** | Preserved |
| **Test A Evidence Verbatim Match Rate** | 94.92% | **100.00%** | **+5.08 pp** — per-span `EvidenceItem.claimed_value` fixed 15 AMBIGUOUS multi-span checks |
| **Test B Original MEP Accuracy (n=20)** | 75.00% | **100.00%** | **+25.00 pp** — `EQUIVALENT_REWRITE` now verifies preserved equipment without triggering admin revalidation |
| **Test B v2 Untouched Cross-Domain (n=20)** | *N/A* | **100.00%** *(CI95: 95.42%–100%)* | Brand-new untouched suite (`thd_input`, `efficiency`, `static_pressure`, `acoustic_level`) |
| **Fresh-Seed Untouched Acc (n=15)** | 95.00% | **96.67%** *(CI95: 88.64%–99.08%)* | Verbatim evidence up from 92.11% to **100.0%** |
| **520-PO Scale End-to-End (Cold)** | 110,019 ms (110.0s) | **5,245.55 ms (5.25s)** | **21.0x faster** via immutable SHA-256 `DocumentSnapshot` store & Pint/TF-IDF LRU caching |
| **520-PO Scale End-to-End (Warm)** | *N/A* | **832.02 ms (0.83s)** | **132.2x faster** than v1 baseline |
| **1,000-PO Scale End-to-End** | *Not benchmarked* | **12,467.10 ms cold / 1,784.49 ms warm** | Peak memory `50.51 MB`, `100%` accuracy & verbatim evidence |
| **Multi-PO Optimization Challenge (n=25)** | *Not benchmarked* | **100.0% feasible / 0.0% opt. gap** | Outperforms `greedy_cheapest` (`0%`), `greedy_min_delay` (`0%`), `coordinated_heuristic` (`20%`) |
| **Independent Adversarial Fixtures (n=4)** | *Not benchmarked* | **4/4 (100%) PASSED** | Tamper invalidation, AIC/SCCR scoping, infeasible rejection, unseen-param abstention |
| **Baselines Accounting (`B0` Text Diff)** | Reported `0.00%` 3-State Acc | **Reported cleanly as `N/A`** | Non-applicable classifier metrics never penalized unfairly |
| **Pareto Chart Dollar Scaling** | Divided cents by `1,000` (`$25000k`) | **Divided cents by `100,000` (`$250k`)** | Centralized in `src/specripple/schemas/money.py` |
| **Hardcoding Audit** | 0 violations | **0 violations** | Verified by `scripts/audit_hardcoding.py` |
| **MCP Tools & Restart Resilience** | 8 tools | **9 tools + cross-process recovery test** | Added `export_decision_certificate` & schema-versioned SQLite jobs |
