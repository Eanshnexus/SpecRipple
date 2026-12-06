# SpecRipple — 5-Minute Demonstration Script & Shot-by-Shot Plan

**Target Duration:** 4 minutes 55 seconds (strictly <= 5:00)  
**Primary Demo Project:** Project Meridian — Data Centre Expansion *(Synthetic Dataset, Seed 20261206)*

---

## Shot-by-Shot Recording Plan & Narration

### 0:00–0:25 — Opening (The Hidden Cost of Spec Revisions)
- **Visual:** `Project Overview` tab (`reports/screenshots/01_overview.png`), cursor hovering KPI cards.
- **Narration:** "In mission-critical data center builds, electrical switchgear has a 30-to-50-week lead time. When an engineering revision bumps short-circuit current rating from 50 kA to 65 kA mid-procurement, conventional PDF tools only tell you a number changed. They don't tell you which purchase orders actually break, which ones are already safe, or how to recover without blowing the critical path. That's SpecRipple: *One specification changes. Know everything it breaks.*"

### 0:25–0:55 — Specification Change
- **Visual:** `Evidence Vault` (`07_evidence_vault.png`) toggling between `spec_rev1.pdf` and `spec_rev2.pdf`, then `addendum_01.pdf`.
- **Narration:** "Here in Project Meridian, we have a base specification, a revised specification with reordered clauses and unit changes, an engineering addendum, five active purchase orders, submittal approvals, and a critical-path schedule."

### 0:55–1:35 — Specialist 1: Delta Intelligence
- **Visual:** `Revision Intelligence` (`02_revisions.png`), clicking filter dropdown and selecting a requirement row.
- **Narration:** "Delta Intelligence aligns clauses semantically across reordered sections. Using Pint unit normalization, it recognizes that `480 V` to `0.48 kV` and `3000 A` to `3.0 kA` are equivalent rewrites—no false alarms. Meanwhile, it isolates three genuine material changes: switchgear SCCR raised from 50 to 65 kA, a coupled breaker interrupting rating revision, and mandatory power quality metering introduced by Addendum 01 via documented precedence rules."

### 1:35–2:15 — Specialist 2: Impact Intelligence & Evidence Drawer
- **Visual:** `Ripple Graph` (`03_ripple_graph.png`), clicking `PO-101` (green), `PO-102` (red), and opening the `Evidence Drawer` (`Verify`).
- **Narration:** "Impact Intelligence selectively propagates those changes across the dependency graph. Look at `PO-101`: its datasheet already certifies 80 kA SCCR, so SpecRipple proves it remains **SATISFIED**—eliminating unnecessary rework. `PO-102` is rated 50 kA and lacks metering, so it's **VIOLATED** and invalidates its submittal approval. Clicking any node opens our independent Evidence Checker, verifying the SHA-256 hash and exact verbatim quote on disk."

### 2:15–2:45 — Trust, Rating Semantics & Targeted RFIs
- **Visual:** `Human Review & RFIs` (`08_human_review.png`), pointing to `RFI-001` and `RFI-002`, clicking `Authorize RFI Dispatch`.
- **Narration:** "Critically, SpecRipple never guesses when evidence is missing. `PO-103` omits SCCR on its datasheet, and `PO-105` lists a 65 kA breaker interrupting rating without an assembly SCCR—a classic NEC 110.10 trap. Both stay **UNRESOLVED** and generate targeted RFI drafts awaiting human authorization."

### 2:45–3:35 — Specialist 3: Recovery Intelligence, Schedule & Counterfactual Simulator
- **Visual:** `Recovery Intelligence` (`04_recovery_pareto.png`) -> `Schedule Intelligence` (`05_schedule_gantt.png`) -> `Counterfactual Sim` (`06_simulator.png`), adjusting budget/disabling an option and clicking `Re-Run Recovery Optimizer`.
- **Narration:** "To fix `PO-102`, Recovery Intelligence runs OR-Tools CP-SAT jointly over procurement rules and CPM schedule precedence. It rejects an unapproved safety-critical 50 kA waiver and an over-budget charter flight, then surfaces four exact Pareto-optimal plans trading cost against delay. In the Counterfactual Simulator, we can disable an option or tighten the budget cap and re-solve live without touching real POs."

### 3:35–4:10 — Genuine Amber MCP Integration
- **Visual:** Terminal running `.venv/Scripts/python.exe scripts/amber_simulator.py project-meridian` + `Agent & MCP Console` (`09_agent_console.png`).
- **Narration:** "SpecRipple is built for Kaya's Amber agent. Here, our Amber Simulator connects over live MCP stdio transport, discovers all eight tools, and chains `diff_specification` into `assess_impact` into `plan_recovery`, returning typed JSON and persistent SQLite job checkpoints."

### 4:10–4:40 — Held-Out Evaluation
- **Visual:** `Benchmark Lab` tab showing real `results/RESULTS.json` metrics.
- **Narration:** "On 40 held-out unseen-template scenarios (Test A) and 20 cross-domain MEP scenarios (Test B), SpecRipple outperforms text-diff and propagate-all baselines, achieves zero hard constraint violations against brute-force optima, and runs 520 commitments in milliseconds—completely offline at zero external API cost."

### 4:40–4:55 — Conclusion
- **Visual:** Return to `Project Overview`.
- **Narration:** "SpecRipple turns specification revisions into verified procurement decisions. Thank you."
