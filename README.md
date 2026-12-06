# SpecRipple — Evidence-Grounded Procurement Change Intelligence

**One specification changes. Know everything it breaks.**  
Built for **Kaya AI Grand Challenge — Track 03: Vertical Agents** (Students Division).

---

![SpecRipple Overview Workbench](reports/screenshots/01_overview.png)

---

## 1. The Procurement Problem

In data center and industrial construction, long-lead equipment such as low- and medium-voltage switchgear is engineered, quoted, submittals-approved, and ordered months before designs stabilize. When engineers issue specification revisions or addenda—such as increasing switchgear short-circuit current rating (`SCCR`) from `50 kA` to `65 kA`—conventional PDF text diffs only report changed lines. They do not determine which purchase orders remain compliant, which violate updated requirements, which lack verified datasheet evidence, or how recovery actions affect the Critical Path Method (CPM) schedule.

## 2. What SpecRipple Does

SpecRipple transforms engineering specification revisions into evidence-backed commitment evaluations, constraint-verified recovery plans, and exportable **Procurement Change Decision Certificates** (PDF and JSON):

- **Selective preservation:** Filters equivalent unit rewrites (`480 V` == `0.48 kV`) and proves which commitments already satisfy the revised specification to prevent unnecessary change orders.
- **Technical rating isolation:** Enforces domain semantics separating breaker interrupting rating (`kAIC`), 30-cycle short-time withstand, operating voltage, and assembly `SCCR` under NEC 110.10.
- **Evidence verification & safe abstention:** Verifies every quotation against an immutable SHA-256 byte-hashed `DocumentSnapshot`, separates administrative submittal revalidation (`REVALIDATE (ADMIN)`) from missing evidence (`UNRESOLVED`), and drafts targeted supplier RFIs.
- **Joint procurement + CPM optimization:** Computes exact non-dominated Cost-vs-Delay Pareto plans via OR-Tools CP-SAT while rejecting unapproved safety-critical waivers, over-budget options, and unavailable suppliers.

## 3. Three-Agent Architecture & ECMR Methodology

SpecRipple exposes three specialist agents sharing one pure-Python core ([`src/specripple/`](src/specripple/)) across FastAPI REST, the React workbench, and the official Python MCP server:

1. **Delta Intelligence (`diff_specification`):** Segments multi-line PDF/DOCX/TXT clauses with verbatim character spans, aligns reordered sections via TF-IDF similarity with domain parameter guards, normalizes units with Pint, resolves contract precedence rules, and classifies `MATERIAL`, `EQUIVALENT_REWRITE`, `EDITORIAL`, and `AMBIGUOUS` changes.
2. **Impact Intelligence (`assess_impact`):** Constructs an 8-layer typed dependency graph (`Specification -> Requirement -> Equipment -> Purchase Order -> Submittal / Inventory -> Delivery -> Installation -> Milestone`), evaluates deterministic 3-state compliance (`SATISFIED` / `VIOLATED` / `UNRESOLVED`), verifies citations independently against SHA-256 `DocumentSnapshot` hashes, computes schedule float, and drafts RFIs.
3. **Recovery Intelligence (`plan_recovery` & `simulate_recovery`):** Solves procurement and Finish-to-Start CPM constraints jointly via CP-SAT epsilon-constraint sweeps, flags `CONDITIONAL_PARTIAL_RECOVERY` honestly when open RFIs remain, powers a live what-if Counterfactual Simulator, and exports PDF/JSON Decision Certificates (`export_decision_certificate`).

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and [`DECISIONS.md`](DECISIONS.md).

## 4. Quick Start

### Prerequisites
- **Python 3.11+** (tested on Python `3.13.15`)
- **Node.js 18+** & `npm` (only if rebuilding the React frontend)

### Setup & Launch (Windows PowerShell)

```powershell
# 1. Create virtual environment and install SpecRipple + dev tools
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# 2. (Optional) Build React frontend if dist/ is not built
Set-Location frontend; npm.cmd install; npm.cmd run build; Set-Location ..

# 3. Start web application + REST API on ready-to-run Project Meridian sample
.\.venv\Scripts\python.exe -m uvicorn specripple.api.app:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`. **Project Meridian** (`datasets/samples/project-meridian/`) is included in the repository so the application runs immediately without generating full benchmark splits first.

### Verification, CLI Demo & Benchmark Reproduction

```powershell
# Run CLI demonstration on synthetic Project Meridian
.\.venv\Scripts\python.exe scripts/run_demo.py

# Run Amber MCP stdio simulator (discovers & chains 9 MCP tools)
.\.venv\Scripts\python.exe scripts/amber_simulator.py project-meridian

# Run static checks, hardcoding audit, and complete test suite
.\.venv\Scripts\python.exe -m ruff check src tests scripts
.\.venv\Scripts\python.exe -m mypy src/specripple
.\.venv\Scripts\python.exe scripts/audit_hardcoding.py
.\.venv\Scripts\python.exe -m pytest -v

# Reconstruct synthetic dev/val/test/scale datasets and reproduce RESULTS.json
.\.venv\Scripts\python.exe scripts/generate_datasets.py
.\.venv\Scripts\python.exe scripts/run_evaluation.py
```

On Linux/macOS, equivalent targets (`make setup`, `make test`, `make demo`, `make eval`, `make lint`, `make audit`) are defined in [`Makefile`](Makefile).

## 5. MCP Interoperability

Start the stdio MCP server with `.venv/Scripts/python.exe -m specripple.mcp_server`. Exposed tools:
`list_projects`, `ingest_project`, `diff_specification`, `assess_impact`, `plan_recovery`, `simulate_recovery`, `analyze_change`, `get_job`, `export_decision_certificate`. See [`docs/MCP.md`](docs/MCP.md).

## 6. Benchmark Summary (`results/RESULTS.json`, v0.3.0)

All measurements ran **100% offline (`$0.00` external API cost)** using deterministic parsing, TF-IDF alignment, Pint unit normalization, validation-fitted Logistic calibration, and OR-Tools CP-SAT:

| Split / Benchmark | Material F1 | 3-State Acc *(CI95)* | False Compliance | Verbatim Evid. | Mean Latency |
|---|---|---|---|---|---|
| **Final Frozen Untouched (`n=40`, 25 Elec + 15 MEP)** | **99.04%** | **98.75%** *(95.6%–99.7%)* | **0.00%** | **100.0%** | **182.9 ms** |
| **Test B v2 Untouched Cross-Domain (`n=20`)** | **100.0%** | **100.0%** *(95.4%–100%)* | **0.00%** | **100.0%** | **143.6 ms** |
| **Test B Original Cross-Domain (`n=20`)** | **100.0%** | **100.0%** *(95.4%–100%)* | **0.00%** | **100.0%** | **157.3 ms** |
| **Regression Test A (`n=40`)** | **97.87%** | **96.88%** *(92.9%–98.7%)* | **0.00%** | **100.0%** | **208.7 ms** |

- **Baselines on Test A:** `B0 — Text-Only Diff` (`42.48%` F1, compliance N/A); `B1 — Propagate Everything` (`25.0%` 3-state accuracy, `100.0%` false-alarm rate); `B2 — Rule-Only` (`83.64%` F1); `B4 — LLM-Only` (*Not run — offline default*).
- **Confidence Calibration (Val-fitted PO-Commitment Calibrator on Test A `n=160`):** `Brier = 0.0228`, `ECE = 0.0001`.
- **Adversarial & Optimization Suites:** `8/8` (`100%`) independent adversarial fixtures passed; `Mixed Portfolio (n=30)` CP-SAT achieved `100.0%` feasibility, `100.0%` infeasible rejection, and `0.00%` optimality gap on feasible instances (vs. `25.0%` feasible for greedy heuristics); `Contention Stress (n=25)` CP-SAT achieved `100.0%` vs. `0.0%` for greedy.
- **Scalability (`DocumentSnapshot` Store):** `520` commitments run in `2,536.9 ms` cold / `355.2 ms` warm (`26.6 MB` heap); `1,000` commitments run in `3,906.1 ms` cold / `590.8 ms` warm (`51.1 MB` heap), both at `100.0%` 3-state accuracy.

See [`docs/EVALUATION.md`](docs/EVALUATION.md), [`docs/DATA.md`](docs/DATA.md), [`SOURCES.md`](SOURCES.md), and [`reports/FINAL_AUDIT.md`](reports/FINAL_AUDIT.md).

## 7. Limitations

- **Digital documents only:** Parses digital PDF, DOCX, TXT/MD, CSV, and JSON; no raster OCR on scanned images or CAD drawings.
- **Offline TF-IDF & rule alignment:** Default runtime does not execute an LLM; optional Gemini extraction (`SPECRIPPLE_ENABLE_LLM=true`) is disabled by default (`B4` not run).
- **Synthetic evaluation:** Quantitative benchmarks and Project Meridian entities are synthetic; `amber_simulator.py` demonstrates local MCP stdio orchestration rather than Kaya production integration.
- **Advisory decision support:** Does not hold Professional Engineer certification or execute commercial PO amendments autonomously. See [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md).

## 8. Team & License

- **Team Members (Students Division):** `[Member 1 Name — Institution]`, `[Member 2 Name — Institution]` *(2–4 student team members required)*
- **License:** MIT License ([`LICENSE`](LICENSE)). AI coding assistance was used during autonomous software engineering; third-party domain terminology sources are documented in [`SOURCES.md`](SOURCES.md).
