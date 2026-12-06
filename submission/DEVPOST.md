# SpecRipple — Devpost Submission Draft (`submission/DEVPOST.md`)

**Selected Track:** Track 03 — Vertical Agents (Amber sub-agents)  
**Division:** Students  
**Team Members:** `[Member 1 Name — Institution]`, `[Member 2 Name — Institution]` *(2–4 student team members required per official rules)*

---

## Tagline
One specification changes. Know everything it breaks.

## Inspiration
In data center and mission-critical construction, long-lead equipment like LV/MV switchgear has 26–58+ week lead times. Engineers routinely issue revision addenda—such as raising short-circuit current rating (SCCR) from 50 kA to 65 kA—after purchase orders are already in fabrication. Traditional PDF diff tools only flag that text changed; they cannot tell a buyer which POs are already safe, which genuinely fail, which lack certified evidence, or how to recover on the critical path.

## What It Does
SpecRipple transforms engineering specification revisions into evidence-backed procurement impact assessments and constraint-verified recovery plans through three independently callable MCP specialists implementing **Evidence-Constrained Minimal Repair (ECMR)**:
1. **Delta Intelligence (`diff_specification`):** Segments clauses with exact source spans, aligns across reordered sections using TF-IDF similarity, normalizes physical units via Pint (`480 V == 0.48 kV`), applies contract precedence rules, and isolates material changes from equivalent rewrites and editorial edits.
2. **Impact Intelligence (`assess_impact`):** Builds an 8-layer typed dependency graph (`Spec -> Requirement -> Equipment -> PO -> Submittal -> Inventory -> Delivery -> Installation -> Milestone`), evaluates deterministic 3-state compliance (`SATISFIED` / `VIOLATED` / `UNRESOLVED`), prevents conflating breaker interrupting capacity (kAIC) with assembly SCCR, independently verifies every citation hash & quote on disk, checks CPM float, and drafts targeted RFIs for missing or conflicting evidence.
3. **Recovery Intelligence (`plan_recovery` & `simulate_recovery`):** Jointly solves procurement constraints and Finish-to-Start CPM scheduling inside OR-Tools CP-SAT, rejects unapproved safety-critical waivers, and computes the exact Cost-vs-Delay Pareto frontier with a live Counterfactual Simulator.

## How We Built It
- **Backend & Specialists:** Python 3.13, FastAPI, Pydantic v2, PyMuPDF, Pint, scikit-learn (TF-IDF + Logistic Calibration), OR-Tools CP-SAT, NetworkX, SQLite (resumable idempotent jobs), ReportLab (truth-first synthetic PDF generator).
- **MCP & Amber Interoperability:** Official Python `mcp` SDK (`MCPServer` over stdio) verified end-to-end by an independent `scripts/amber_simulator.py` client.
- **Frontend:** React, TypeScript, Vite, `@xyflow/react` (interactive Ripple Graph), Recharts (Pareto frontier & calibration curves), and an enterprise engineering UI.

## Core Technical Contribution & Evaluation Results
All quantitative results below were measured offline (`$0.00` external API cost) on synthetic truth-first held-out benchmarks (`results/RESULTS.json`):
- **Held-Out Test A (Unseen Template Family, n=40):** `97.87%` Material Change F1 (`100%` equivalent rewrite detection), `96.88%` 3-state compliance accuracy (`100%` Violation F1, `6.25%` false-alarm rate vs. `100%` for propagate-all), `94.92%` verbatim evidence verification, `0.00%` recovery optimality gap against brute-force optima, `ECE = 0.0176`, `432.78 ms` mean latency.
- **Held-Out Test B (Cross-Domain MEP: UPS, Generators, Chillers, CRAH, n=20):** `100%` Material Change F1, `100%` Violation F1, `75.0%` 3-state accuracy (reported separately).
- **520-Commitment Scale Test:** `100%` 3-state accuracy, `19.94 MB` peak memory, `6.66 ms` CP-SAT recovery solve time.

## Challenges & What We Learned
- **Unit equivalence vs. physical rating semantics:** Sharing units (`kA`) does not make breaker interrupting rating (`kAIC`), busbar 30-cycle withstand, and assembly SCCR interchangeable. Explicit semantic typing prevented false compliance approvals.
- **Evidence verification integrity:** Independent SHA-256 + canonical PDF/CSV span re-reading ensures findings never rely on unverified text.

## Future Work
- OCR support for scanned legacy vendor submittals and CAD schedule tables.
- Optional cloud LLM extraction for highly unstructured narrative addenda (schema already implemented in `semantic/llm_adapter.py`).
- Direct webhook/MCP integration with Kaya AI's production Amber orchestrator.
