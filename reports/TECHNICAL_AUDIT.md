# Rigorous Technical Audit (`reports/TECHNICAL_AUDIT.md`)

**Date:** 2026-12-06  
**Audited Revision:** `9f9f745` (`v0.1.0-phase1-baseline`)

## 1. Subsystem-by-Subsystem Audit

| Subsystem | Module(s) | Findings & Integrity Assessment | Required Hardening |
|---|---|---|---|
| **Document Extraction** | `extraction/spec_parser.py` | Clean PyMuPDF/DOCX/TXT canonical extraction preserving `char_start`/`char_end`/`page`. No OCR for scanned PDFs (must remain honestly disclosed). Unknown parameters with numeric values are skipped if no descriptor matches above 0.22 threshold — should extract unknown numeric clauses as `unknown_parameter` so they trigger `UNRESOLVED` instead of being silently dropped. | Extract numeric clauses even when parameter is unknown (`unknown_parameter`), preserving safe `UNRESOLVED` abstention. |
| **Requirement Interpretation & Units** | `extraction/units.py`, `agents/delta.py` | Pint normalization (`480 V` ↔ `0.48 kV`) works accurately. `AIC` vs `30-cycle withstand` vs `assembly SCCR` strictly separated. Precedence resolution works cleanly; conflicting addenda without rules produce `AMBIGUOUS`. | Preserve rating-semantic isolation; add support for negative/conditional clauses in adversarial fixtures. |
| **Semantic Alignment** | `semantic/aligner.py` | Hybrid word + char n-gram TF-IDF cosine similarity + semantic gate. Completely independent of Test A template strings (`family_heldout_modular`). | Evaluate lightweight dense/SVD semantic representation vs TF-IDF on unseen domain phrasing. |
| **Entity Linking & Compliance** | `compliance/evaluator.py`, `agents/impact.py` | Links PO → Equipment → Submittal strictly by documented IDs. Evaluates `SATISFIED`/`VIOLATED`/`UNRESOLVED` deterministically. **Defect:** `EQUIVALENT_REWRITE` clauses were excluded from verification, causing `PO-MEP-104` in Test B to return `UNAFFECTED` instead of `SATISFIED`. | Verify `EQUIVALENT_REWRITE` commitments as `SATISFIED` (`affected=False`, `revalidation_required=False`). |
| **Evidence Validation** | `evidence_check.py` | **Defect 1:** Re-opens PDFs and re-hashes from disk per citation (`99.9s` at 520 POs). **Defect 2:** `impact.py` passes `[req.value, obs_val]` positionally, failing on 3-item `AMBIGUOUS` evidence lists (`94.92%` verbatim rate). | Build immutable byte-hashed `DocumentSnapshot` store; associate expected values explicitly per `EvidenceItem`. |
| **Confidence Calibration & Escalation** | `confidence/calibrator.py`, `agents/impact.py` | **Defect 1:** Calibration binary target in `runner.py` mixed PO-level overall state with finding-level state (`eval_state == gt_by_po[...]`), inflating error signal on compliant metering sub-checks of violated POs. **Defect 2:** `App.tsx` shows `RFI / REVIEW` for administrative `reval_req`, conflating revalidation with RFI escalation. | Calibrate strictly on finding-level correctness; separate `REVALIDATE` (admin) from `RFI_REQUIRED` (technical uncertainty). |
| **Schedule & Optimization** | `scheduling/cpm.py`, `optimization/solver.py` | CPM DAG cycle check and float calculations are exact. OR-Tools CP-SAT epsilon-constraint Pareto frontier matches brute-force truth. **Defect:** `Pareto` chart in `run_evaluation.py` had `/ 1000.0` instead of `/ 100_000.0` (`cents` → `$k USD`). Also, existing benchmarks lacked multi-PO shared-resource contention to stress CP-SAT vs greedy heuristics. | Fix financial unit conversion + add regression tests; build multi-PO Optimization Challenge Suite; label partial recovery when unresolved blockers exist. |
| **Data Leakage & Independence** | `datagen/world.py`, `eval/runner.py` | Ground truth lives strictly in `benchmarks/ground_truth/`. `audit_hardcoding.py` verifies `0` demo IDs/answers in runtime code. **Gap:** Held-out `test_b` had only 4 fixed patterns, and `B0` was assigned `0.0` compliance accuracy instead of `N/A`. | Report `N/A` for non-applicable baseline metrics; add independent hand-authored adversarial fixtures + untouched `test_b_v2`. |
| **MCP, Jobs & BYOD** | `mcp_server.py`, `jobs/store.py`, `api/app.py` | Official `MCPServer` works over stdio. SQLite job checkpointing works. **Gap:** Need explicit cross-process restart recovery test and browser-level BYOD upload E2E test with an external project folder. | Add process-restart MCP & SQLite resume test + real browser BYOD upload E2E test. |

## 2. Template Family Independence Verification

Inspected `src/specripple/datagen/catalog.py`:
- `dev` and `val` use `family_ufgs_tabular`, `family_csi_narrative`, `family_engineer_memo`.
- `test_a` exclusively uses `family_heldout_modular` (`Clause X | Name :: ... minimum threshold of ...` / `nominal target of ...`).
- `src/specripple/extraction/spec_parser.py` contains **zero** references to `family_heldout_modular` phrasing constants (`discretionary provision`, `nominal target of`, `verify a minimum threshold`).
