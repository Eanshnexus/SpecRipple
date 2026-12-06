# SpecRipple — Devpost Submission (`submission/DEVPOST.md`)

**Selected Track:** Track 03 — Vertical Agents (Amber sub-agents)  
**Division:** Students  
**Team Name:** Team Hack_Nexus  
**Institution:** Vellore Institute of Technology, Vellore  
**Team Members:** Ekkansh Gupta, Param Vansh Singh, Aditya Srivastava  
---

## Tagline
One specification changes. Know everything it breaks.

## Summary
SpecRipple identifies how engineering specification revisions affect existing construction procurement commitments. Its three interoperable specialists detect meaningful technical changes, verify which equipment remains compliant, trace downstream scheduling consequences, and calculate constraint-verified recovery alternatives with PDF and JSON Decision Certificates.

## The Problem
In data center and mission-critical projects, switchgear, UPS systems, and cooling packages are committed months before designs freeze. When an engineering revision or addendum modifies ratings—such as raising assembly short-circuit current rating (SCCR) from 50 kA to 65 kA—standard PDF comparison only shows changed characters. Buyers still cannot tell which POs are already compliant, which fail updated requirements, which datasheets omit critical ratings, or which recovery path respects shared yard inventory, budgets, and CPM milestones.

## What SpecRipple Does (ECMR Methodology)
SpecRipple implements **Evidence-Constrained Minimal Repair (ECMR)** via three independently callable MCP specialists sharing one pure-Python core:
1. **Delta Intelligence (`diff_specification`):** Extracts multi-line PDF/DOCX/TXT clauses with exact character spans, aligns reordered requirements via TF-IDF similarity, normalizes units via Pint (`480 V == 0.48 kV`), applies documented precedence rules, and separates `MATERIAL` changes from `EQUIVALENT_REWRITE`, `EDITORIAL`, and `AMBIGUOUS` revisions.
2. **Impact Intelligence (`assess_impact`):** Builds an 8-layer typed dependency graph rendered in a causal Focused Path view (`10 of 27 nodes` on Project Meridian's violated PO), enforces deterministic 3-state compliance (`SATISFIED` / `VIOLATED` / `UNRESOLVED`), prevents conflating breaker interrupting capacity (`kAIC`) or 30-cycle withstand with assembly `SCCR`, verifies every citation against an immutable byte-hashed SHA-256 `DocumentSnapshot` store, separates administrative submittal revalidation (`REVALIDATE (ADMIN)`) from unresolved vendor RFIs, and drafts targeted supplier RFIs.
3. **Recovery Intelligence (`plan_recovery`, `simulate_recovery`, `export_decision_certificate`):** Jointly optimizes shared inventory, crew units, budget caps, approval prerequisites, and Finish-to-Start CPM precedence in OR-Tools CP-SAT. Rejects unapproved safety-critical waivers automatically, surfaces Cost-vs-Delay Pareto plans with explicit delay-penalty breakdowns, flags `CONDITIONAL_PARTIAL_RECOVERY` whenever open RFIs remain, powers a live Counterfactual Simulator, and exports PDF/JSON Decision Certificates.

## Architecture, Models & Inference Cost
- **Models & Solvers:** Canonical text extraction (`PyMuPDF`, `python-docx`), word/char TF-IDF clause alignment + validation-fitted Logistic calibration (`scikit-learn`), deterministic physical unit conversion (`Pint`), CPM DAG pass (`NetworkX`), exact MILP/Pareto recovery (`OR-Tools CP-SAT`), and SQLite checkpointed job persistence (`specripple.db`).
- **Offline Operation & Latency:** Runs 100% offline with **$0.00 external API cost** and `~183 ms` mean latency per 4-PO project (`~2.5s` cold / `0.36s` warm at 520 commitments). An optional cloud LLM adapter exists behind `SPECRIPPLE_ENABLE_LLM=true` and is disabled by default.
- **MCP Interoperability:** Exposes 9 typed tools via the official Python `mcp` SDK (`stdio`), dynamically introspected in the React UI and verified end-to-end by an independent local simulator (`scripts/amber_simulator.py`).

## Evaluation Results (`results/RESULTS.json`, Synthetic Truth-First Benchmarks)
- **Final Frozen Untouched Evaluation (`n=40`, 25 electrical + 15 MEP, 160 POs):** `99.04%` Material Change F1, `98.75%` 3-state accuracy (95% Wilson CI `[95.56%, 99.66%]`), `0.00%` false-compliance rate, `100.0%` escalation coverage, `100.0%` verbatim evidence verification, `0.00%` recovery optimality gap.
- **Cross-Domain MEP (`n=20` Test B Original + `n=20` Untouched Test B v2):** `100.0%` Material Change F1, `100.0%` 3-state accuracy, `100.0%` verbatim evidence.
- **Regression Test A (`n=40`):** `97.87%` Material F1, `96.88%` 3-state accuracy (`0.00%` false-compliance rate, `6.25%` false-alarm rate vs. `100.0%` for propagate-all; `B0` text-diff compliance reported as N/A).
- **Commitment-Level Calibration (`n=160` Test A commitments):** `Brier = 0.0228`, `ECE = 0.0001`.
- **Independent Adversarial Suite (`n=8` hand-authored fixtures):** `8/8` (`100%`) passed (unit scoping, AIC-vs-SCCR trap, 1-byte tamper invalidation, incomplete recovery infeasibility, 30-cycle qualifier mismatch, multi-line negative ceilings, conflicting addenda without precedence, partial waiver rejection).
- **Optimization Portfolio (`Mixed n=30` + `Contention Stress n=25`):** CP-SAT achieved `100.0%` feasibility, `100.0%` infeasible detection, and `0.00%` optimality gap on feasible instances (vs. `25.0%` feasible on Mixed and `0.0%` on Contention for greedy heuristics).
- **Scalability (`DocumentSnapshot` Cache):** `520` POs in `2,536.9 ms` cold / `355.2 ms` warm (`26.6 MB` heap); `1,000` POs in `3,906.1 ms` cold / `590.8 ms` warm (`51.1 MB` heap), both at `100.0%` accuracy.

## Honest Limitations & Disclosures
- All benchmark suites and Project Meridian entities are synthetic; BYOD workflows support digital PDF/DOCX/TXT/CSV/JSON uploads without raster image OCR.
- `amber_simulator.py` demonstrates local MCP stdio interoperability and is not connected to Kaya AI's private production environment.
- Decisions and Decision Certificates are advisory engineering aids, not formal PE sign-offs.
