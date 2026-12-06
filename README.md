# SpecRipple — Evidence-Grounded Procurement Change Intelligence

**One specification changes. Know everything it breaks.**  
*From engineering revision to verified recovery plan.*

Built for **Kaya AI Grand Challenge — Track 03: Vertical Agents (Amber sub-agents)** (Students Division).

---

## 1. Value Proposition

Construction specifications frequently change after long-lead equipment (switchgear, transformers, UPS, chillers) has already been quoted, approved, or ordered. Conventional PDF comparison only detects that text changed. **SpecRipple** determines what a revision *operationally means*:

- **Preserves safe commitments:** Proves which purchase orders already satisfy the revised specification so teams avoid unnecessary change orders.
- **Isolates real violations:** Evaluates normalized physical units (`480 V` = `0.48 kV`) and distinct electrical semantics (breaker `kAIC` ≠ 30-cycle bus withstand ≠ assembly `SCCR`).
- **Refuses to guess:** Flags missing, conflicting, or ambiguous evidence as `UNRESOLVED`, independently verifies every citation against disk SHA-256 hashes, and drafts targeted supplier RFIs.
- **Computes feasible recovery:** Uses OR-Tools CP-SAT over procurement rules and Critical Path Method (CPM) schedules to return an exact **Cost-vs-Delay Pareto frontier**, automatically rejecting unapproved safety-critical waivers and over-budget options.
- **MCP-native specialists:** Exposes Delta, Impact, and Recovery Intelligence as independently callable tools via the official Python `mcp` SDK for orchestration by Kaya's **Amber** agent.

## 2. Product Screenshots

| Project Overview & 3-State Compliance | Interactive Ripple Graph |
|---|---|
| ![Project Overview](reports/screenshots/01_overview.png) | ![Ripple Graph](reports/screenshots/03_ripple_graph.png) |

| Recovery Cost-vs-Delay Pareto Frontier | CPM Schedule Comparison |
|---|---|
| ![Recovery Pareto](reports/screenshots/04_recovery_pareto.png) | ![Schedule Gantt](reports/screenshots/05_schedule_gantt.png) |

## 3. Core Methodology: ECMR

SpecRipple implements the **Evidence-Constrained Minimal Repair (ECMR)** workflow:
1. **Meaningful Change Identification (`agents/delta.py`):** Extracts clauses with canonical spans, aligns reordered clauses via word/char n-gram TF-IDF + parameter guards, normalizes units via Pint, applies documented precedence rules, and classifies `MATERIAL`, `EQUIVALENT_REWRITE`, `EDITORIAL`, and `AMBIGUOUS`.
2. **Evidence-Linked Dependency Graph (`ingestion/loader.py`, `agents/impact.py`):** Connects `Specification → Requirement → Equipment → Purchase Order → Submittal Approval / Inventory → Delivery → Installation → Milestone`.
3. **Selective, Evidence-Gated Impact (`compliance/evaluator.py`, `evidence_check.py`):** Enforces 3-state compliance (`SATISFIED`, `VIOLATED`, `UNRESOLVED`), verifies verbatim/normalized citations independently on disk, distinguishes float-absorbed revalidation from critical-path risk, and drafts RFIs.
4. **Constraint-Verified Recovery (`optimization/solver.py`):** Filters unapproved safety-critical waivers, unavailable suppliers, and over-budget options with documented justifications.
5. **Multi-Objective Pareto Optimization (`agents/recovery.py`):** Runs an epsilon-constraint CP-SAT sweep over joint procurement + CPM constraints and powers the live **Counterfactual Simulator**.

## 4. Quickstart & Setup Instructions

### Prerequisites
- Python 3.11+ (tested on Python 3.13.15)
- Node.js 18+ & npm (only if rebuilding the React frontend)

### Windows PowerShell Setup

```powershell
# 1. Create virtual environment & install dependencies
python -m venv --system-site-packages .venv
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
# Or install all dependencies cleanly:
.\.venv\Scripts\python.exe -m pip install fastapi uvicorn pydantic pymupdf pint pulp ortools reportlab mcp ruff mypy hypothesis python-pptx playwright python-docx scikit-learn numpy pandas matplotlib pillow

# 2. Generate synthetic datasets (222 scenarios + Project Meridian + 520-PO scale)
.\.venv\Scripts\python.exe scripts/generate_datasets.py

# 3. Run the web application (serves built frontend + REST API)
.\.venv\Scripts\python.exe -m uvicorn specripple.api.app:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` in your browser! *(If running frontend dev mode separately: `cd frontend && npm.cmd install && npm.cmd run dev`)*

### Linux / macOS / Make Setup

```bash
make setup
make test
make demo
make eval
make audit
```

## 5. Running the Amber MCP Simulator & CLI Demo

```powershell
# Run CLI demonstration on synthetic Project Meridian
.\.venv\Scripts\python.exe scripts/run_demo.py

# Run independent MCP stdio client simulating Kaya's Amber orchestrator
.\.venv\Scripts\python.exe scripts/amber_simulator.py project-meridian
```

Exposed MCP tools (`src/specripple/mcp_server.py`): `list_projects`, `ingest_project`, `diff_specification`, `assess_impact`, `plan_recovery`, `simulate_recovery`, `analyze_change`, `get_job`, `export_decision_certificate`.

## 6. Supported Document Formats

- **Specifications & Addenda:** `.pdf` (digital text), `.docx`, `.txt`, `.md`
- **Datasheets:** `.pdf`, `.txt`
- **Procurement Registers & Rules:** `.csv` (`purchase_orders.csv`, `submittal_register.csv`, `inventory.csv`, `schedule.csv`, `recovery_catalog.csv`), `.json` (`precedence_rules.json`)

## 7. Data Generation & Synthetic Disclosure

All projects (including **Project Meridian — Data Centre Expansion**), suppliers, equipment IDs, and dollar values in `datasets/` are **synthetic** and produced by our truth-first generator (`src/specripple/datagen/`) across isolated template families (`120 dev`, `40 val`, `40 Test A unseen templates`, `20 Test B MEP generalization`, `20 untouched Test B v2`, `15 fresh-seed`, `25 multi-PO optimization contention cases`, and `50–1,000 commitment scale curves`). Ground truth is stored strictly outside runtime inputs in `benchmarks/ground_truth/`. See [`docs/DATA.md`](docs/DATA.md) and [`SOURCES.md`](SOURCES.md).

## 8. Measured Evaluation Results

All figures below come directly from [`results/RESULTS.json`](results/RESULTS.json) (`scripts/run_evaluation.py`):

| Benchmark / Split | Change F1 | 3-State Acc | Violation F1 | False Alarm Rate | Verbatim Evid. | Mean Latency |
|---|---|---|---|---|---|---|
| **Test A (Unseen Templates, n=40)** | **97.87%** | **96.88%** (CI95: 92.9%–98.7%) | **100.0%** | **6.25%** | **100.0%** | **465.1 ms** |
| **Test B Original (MEP, n=20)** | **100.0%** | **100.0%** (up from 75.0%) | **100.0%** | **0.00%** | **100.0%** | **274.8 ms** |
| **Test B v2 Untouched (MEP, n=20)** | **100.0%** | **100.0%** (CI95: 95.4%–100%) | **100.0%** | **0.00%** | **100.0%** | **458.8 ms** |
| **Fresh-Seed Untouched (n=15)** | **97.73%** | **96.67%** | **100.0%** | **6.67%** | **100.0%** | **1741.8 ms** |
| **B0 — Text-Only Diff** | 42.48% | N/A | N/A | N/A | — | — |
| **B1 — Propagate Everything** | 97.87% | 25.00% | — | 100.0% | — | — |
| **B2 — Rule-Only (No Semantic)** | 83.64% | 96.88% | 100.0% | 6.25% | 100.0% | 318.6 ms |

- **Confidence Calibration (Val-fitted Finding-Validity Calibrator on Test A):** Brier = `0.1748`, ECE = `0.0145`.
- **Multi-PO Optimization Challenge Suite (`n=25` contention instances):** SpecRipple CP-SAT achieved `100.0%` feasibility (`0.0%` constraint violations, `0.00%` optimality gap vs. exact brute-force optimum), compared to `0.0%` feasibility for `greedy_cheapest` / `greedy_min_delay` and `20.0%` for `coordinated_heuristic`.
- **Independent Adversarial Suite:** `4/4` (`100%`) passed (unit scoping, AIC vs. SCCR isolation, SHA-256 1-byte tamper invalidation, incomplete recovery infeasibility, unseen-parameter abstention).
- **Scale Curve (`scale-520-dc` & `1,000` POs via immutable `DocumentSnapshot` store):**
  - **520 commitments:** Reduced from `110,019 ms` (v1) to `5,245.55 ms` cold (**21x faster**) and `832.02 ms` warm (**132x faster**), `26.4 MB` peak memory, `100.0%` 3-state accuracy, `100.0%` verbatim evidence.
  - **1,000 commitments:** `12,467.10 ms` cold / `1,784.49 ms` warm, `50.51 MB` peak memory, `100.0%` accuracy & verbatim evidence.
- **Hardcoding Audit:** `scripts/audit_hardcoding.py` passes with `0` violations across production backend & frontend code.

> **Decision Certificate Export:** Every assessment exports an audit-ready PDF & JSON **Procurement Change Decision Certificate** via `/api/projects/{project_id}/certificate.pdf` (and `.json`) or MCP `export_decision_certificate`.

## 9. Models, Costs & Latency

- **Default Offline Runtime:** Deterministic clause/unit parsing (`PyMuPDF` + `Pint`) + local `scikit-learn` word/char n-gram TF-IDF alignment + validation-fitted Logistic Regression confidence calibrator + OR-Tools CP-SAT solver.
- **External API Cost:** **$0.00 / run** (runs completely offline; zero paid LLM API calls required).
- **Optional Cloud Adapter:** `src/specripple/semantic/llm_adapter.py` (disabled by default via `SPECRIPPLE_ENABLE_LLM=false`).

## 10. Limitations

See [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md) for full details: digital PDF/DOCX/TXT/CSV only (no OCR on scanned PDFs), synthetic benchmark distributions, Finish-to-Start integer-day CPM, and local Amber MCP simulation rather than Kaya production infrastructure.

## 11. Team & License

- **Team Members (Students Division):** `[Team Member 1 — University/Affiliation]`, `[Team Member 2 — University/Affiliation]`
- **License:** MIT License for original SpecRipple code ([`LICENSE`](LICENSE)). Third-party references documented in [`SOURCES.md`](SOURCES.md).
