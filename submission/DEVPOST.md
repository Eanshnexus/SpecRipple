# SpecRipple — Devpost Submission Draft (`submission/DEVPOST.md`)

**Selected Track:** Track 03 — Vertical Agents (Amber sub-agents)  
**Division:** Students  
**Team Members:** `[Member 1 Name — Institution]`, `[Member 2 Name — Institution]` *(2–4 student team members required per official rules)*

---

## Tagline
One specification changes. Know everything it breaks.

## Inspiration
In data center and mission-critical construction, long-lead equipment like LV/MV switchgear carries 26–58+ week lead times. Engineers routinely issue revision addenda—such as raising short-circuit current rating (SCCR) from 50 kA to 65 kA—after purchase orders are already quoted or in fabrication. Traditional PDF diff tools only flag that text changed; they cannot tell a buyer which POs are already safe, which genuinely violate the spec, which lack certified evidence, or how to recover on the critical path.

## What It Does
SpecRipple transforms engineering specification revisions into evidence-backed procurement impact assessments, constraint-verified recovery plans, and exportable **Procurement Change Decision Certificates (PDF + JSON)** through three independently callable MCP specialists implementing **Evidence-Constrained Minimal Repair (ECMR)**:
1. **Delta Intelligence (`diff_specification`):** Segments clauses with exact source spans, aligns across reordered sections using TF-IDF similarity, normalizes physical units via Pint (`480 V == 0.48 kV`), applies contract precedence rules, and isolates material changes from equivalent rewrites and editorial edits.
2. **Impact Intelligence (`assess_impact`):** Builds an 8-layer typed dependency graph (`Spec -> Requirement -> Equipment -> PO -> Submittal -> Inventory -> Delivery -> Installation -> Milestone`), evaluates deterministic 3-state compliance (`SATISFIED` / `VIOLATED` / `UNRESOLVED`), prevents conflating breaker interrupting capacity (kAIC) with assembly SCCR, independently verifies every citation against an immutable byte-hashed `DocumentSnapshot` store, checks CPM float vs. critical path, separates administrative submittal revalidation (`REVALIDATE (ADMIN)`) from unresolved vendor RFIs, and drafts targeted RFI notices.
3. **Recovery Intelligence (`plan_recovery`, `simulate_recovery`, `export_decision_certificate`):** Jointly solves shared procurement constraints (inventory, crew, budget, safety approvals) and Finish-to-Start CPM scheduling inside OR-Tools CP-SAT, rejects unapproved safety-critical waivers, flags conditional/partial readiness honestly when open RFIs remain, and computes the exact Cost-vs-Delay Pareto frontier with a live Counterfactual Simulator.

## How We Built It
- **Backend & Specialists:** Python 3.13, FastAPI, Pydantic v2, PyMuPDF, immutable SHA-256 `DocumentSnapshot` store, Pint, scikit-learn (TF-IDF + Finding-Validity Logistic Calibration), OR-Tools CP-SAT, NetworkX, SQLite (cross-process resumable idempotent jobs), ReportLab (synthetic PDF generator & Decision Certificates).
- **MCP & Amber Interoperability:** Official Python `mcp` SDK (`MCPServer` over stdio exposing 9 typed tools) verified end-to-end by an independent `scripts/amber_simulator.py` client.
- **Frontend:** React, TypeScript, Vite, `@xyflow/react` (Focused-by-default interactive Ripple Graph), Recharts (Pareto frontier in `$k USD`, calibration curves), Decision Certificate export buttons, and Bring-Your-Own-Documents (BYOD) workflow verified by headless Playwright E2E tests.

## Core Technical Contribution & Evaluation Results
All quantitative results below were measured offline (`$0.00` external API cost) from the frozen build (`results/RESULTS.json`):
- **Held-Out Test A (Unseen Template Family, n=40):** `97.87%` Material Change F1 (`100%` equivalent rewrite detection), `96.88%` 3-state compliance accuracy (`100%` Violation F1, `6.25%` false-alarm rate vs. `100%` for propagate-all), `100.0%` verbatim evidence verification, `0.00%` recovery optimality gap against exact brute-force optima, `ECE = 0.0145`, `465.13 ms` mean latency.
- **Cross-Domain MEP Generalization (`n=20` Original + `n=20` Untouched Test B v2):** `100.0%` Material Change F1, `100.0%` 3-state accuracy, `100.0%` Violation F1, and `100.0%` verbatim evidence match across unseen parameters (`THD`, `efficiency`, `static_pressure`, `acoustic_level`).
- **Multi-PO Optimization Challenge Suite (`n=25` Contention Instances):** SpecRipple CP-SAT achieved `100.0%` feasibility (`0.0%` constraint violations, `0.00%` optimality gap), whereas `greedy_cheapest` (`0.0%`), `greedy_min_delay` (`0.0%`), and `coordinated_heuristic` (`20.0%`) violated shared inventory/crew constraints.
- **Independent Adversarial Suite:** `4/4` (`100%`) passed (negative/unit scoping + AIC vs. SCCR trap, 1-byte SHA-256 tamper invalidation, incomplete recovery `INFEASIBLE` honesty, unseen out-of-domain parameter abstention).
- **Scalability (`50–1,000` Commitments, Cold vs. Warm Snapshot Cache):** `520` commitments reduced from `110.0s` (v1) to `5.25s` cold (`21x` speedup) and `0.83s` warm (`132x` speedup) at `100.0%` 3-state accuracy; `1,000` commitments run in `12.47s` cold / `1.78s` warm.

## Challenges & What We Learned
- **Unit equivalence vs. physical rating semantics:** Sharing units (`kA`) does not make breaker interrupting rating (`kAIC`), busbar 30-cycle withstand, and assembly SCCR interchangeable. Explicit semantic typing prevented false compliance approvals.
- **Immutable byte-hashed snapshot caching:** Eliminated repeated PDF reopening without compromising independent SHA-256 citation verification—even a 1-byte tamper on disk immediately invalidates the snapshot.

## Future Work
- OCR support for scanned legacy vendor submittals and CAD schedule tables.
- Optional cloud LLM extraction for highly unstructured narrative addenda (schema already implemented in `semantic/llm_adapter.py`).
- Direct webhook/MCP integration with Kaya AI's production Amber orchestrator.
