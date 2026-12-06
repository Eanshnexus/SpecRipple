# SpecRipple

**Evidence-Grounded Procurement Change Intelligence**  
**One specification changes. Know everything it breaks.**

Built for the **Kaya AI Grand Challenge — Track 03: Vertical Agents** (Students Division).

![SpecRipple Landing Page](reports/screenshots/00_landing.png)

---

## Overview & Problem Statement

In mission-critical construction—such as data centers, substations, and industrial facilities—long-lead engineered equipment is quoted, approved in submittals, and placed on purchase orders months before design drawings freeze. When engineering revisions or addenda modify technical parameters (for example, raising assembly short-circuit current rating from `50 kA` to `65 kA`), conventional text diffs only report changed lines.

Procurement managers still face four hard operational questions:

1. Which existing purchase orders remain compliant despite reworded text or unit conversions (`480 V == 0.48 kV`)?
2. Which commitments genuinely fail new requirements or conflate distinct engineering quantities (e.g., breaker interrupting rating `AIC` vs. assembly `SCCR` under NEC 110.10)?
3. Which purchase orders lack verified supplier datasheet proof and require targeted clarification rather than guesswork?
4. Which corrective procurement and expediting path minimizes total project impact (expenditure plus schedule delay penalty) across shared yard inventory, budgets, approvals, and Critical Path Method (CPM) dependencies?

SpecRipple answers all four questions deterministically with cryptographically hashed verbatim evidence.

---

## Core Capabilities

- **Selective Commitment Preservation:** Separates `MATERIAL` revisions from `EQUIVALENT_REWRITE`, `EDITORIAL`, and `AMBIGUOUS` clauses under contract precedence rules so compliant purchase orders are preserved without unnecessary amendments.
- **Technical Domain Isolation:** Guards against false compliance by isolating device interrupting capacity (`kAIC`), 30-cycle withstand duration, and assembly `SCCR`.
- **SHA-256 Verbatim Evidence Verification:** Independently checks every extracted specification clause and vendor datasheet quote against an immutable byte-hashed `DocumentSnapshot` store (`verified_verbatim`, `verified_normalized`, or conservative escalation).
- **Three-State Compliance Propagation & RFIs:** Assigns `SATISFIED`, `VIOLATED`, or `UNRESOLVED` across an 8-layer typed dependency graph (`Specification -> Requirement -> Equipment -> Purchase Order -> Submittal / Inventory -> Delivery -> Installation -> Milestone`), separating administrative submittal revalidation from missing supplier proof and drafting targeted RFIs.
- **Joint Procurement & CPM Optimization:** Computes Cost-vs-Delay Pareto plans via OR-Tools CP-SAT under budget caps, shared staging inventory, crew limits, and Finish-to-Start schedule precedence while rejecting unapproved safety-critical waivers.
- **Interactive Workbench & Exportable Certificates:** Includes an introductory product landing page, 11 specialized workspace views (Overview, Revision Intelligence, Ripple Graph, Recovery Intelligence, Schedule Gantt, Counterfactual Simulator, Evidence Vault, Human Review & RFIs, Agent & MCP Console, Benchmark Lab, BYOD Upload), and PDF/JSON Decision Certificates.

---

## Methodology: Evidence-Constrained Minimal Repair (ECMR)

ECMR enforces five operational principles: **detect meaningful changes**, **verify evidence**, **preserve compliant commitments**, **repair genuine failures**, and **escalate uncertainty**.

Rather than propagating every text edit downstream or allowing generative assumptions to fill datasheet gaps, ECMR gates every compliance state and recovery action on traceable source spans. When technical proof is absent or addenda conflict without precedence, SpecRipple abstains (`UNRESOLVED`), reports conditional partial readiness (`CONDITIONAL_PARTIAL_RECOVERY`) rather than false full readiness, and generates targeted RFIs.

---

## Three-Specialist Architecture

Three modular specialists share a pure-Python core ([`src/specripple/`](src/specripple/)) exposed through FastAPI REST, the React + TypeScript workbench ([`frontend/`](frontend/)), and the official Python MCP server:

1. **Delta Intelligence (`diff_specification`):** Extracts multi-line clauses from digital PDF, DOCX, TXT, CSV, and JSON inputs with character offsets; aligns reordered clauses via character/word TF-IDF cosine similarity with parameter guards; normalizes physical units with Pint; resolves contract precedence rules; and classifies material changes.
2. **Impact Intelligence (`assess_impact`):** Links requirements to equipment, purchase orders, submittals, inventory, deliveries, and CPM activities; enforces deterministic 3-state evaluation (`SATISFIED` / `VIOLATED` / `UNRESOLVED`); verifies citations against SHA-256 file hashes; calibrates decision confidence; and drafts supplier RFIs.
3. **Recovery Intelligence (`plan_recovery`, `simulate_recovery`, `export_decision_certificate`):** Solves constrained mixed-integer recovery plans via CP-SAT epsilon-constraint sweeps over direct expenditure, disruption cost, and schedule delay penalties; verifies forward/backward CPM passes; powers live counterfactual simulations; and generates PDF/JSON Decision Certificates.

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and [`DECISIONS.md`](DECISIONS.md) for architectural records.

---

## Frontend Screenshots

All screenshots below are captured directly from the verified production UI ([`reports/screenshots/`](reports/screenshots/)):

| Project Overview & PO Matrix | Causal Dependency Ripple Graph |
|---|---|
| ![Project Overview](reports/screenshots/01_overview.png) | ![Ripple Graph](reports/screenshots/03_ripple_graph.png) |

| Recovery Pareto Optimization | Agent & Live 9-Tool MCP Console |
|---|---|
| ![Recovery Intelligence](reports/screenshots/04_recovery_pareto.png) | ![Agent Console](reports/screenshots/09_agent_console.png) |

---

## Project Meridian Scenario & Commercial Illustration

*Disclosure: Project Meridian (`datasets/samples/project-meridian/`) and all supplier names, equipment tags, and financial figures are synthetic data created for testing and demonstration—not a real construction customer deployment or realised savings.*

- **Engineering Revision:** Switchgear short-circuit rating raised from **`50 kA` to `65 kA`** alongside an addendum requiring integrated power quality metering (`2.1.5`) and equivalent voltage/current unit rewrites (`480 V == 0.48 kV`).
- **Procurement Impact Across 5 Active Purchase Orders (17 Requirement Links):**
  - **2 Satisfied (Preserved):** Compliant orders verified without unnecessary PO cancellations.
  - **1 Violated (`PO-102`):** Confirmed assembly SCCR and metering shortfall triggering corrective action.
  - **2 Unresolved (`PO-103`, `PO-105`):** Datasheets list device AIC without assembly SCCR proof, triggering targeted supplier RFIs instead of guessing compliance.
- **Commercial Value Illustration:** Recommended recovery plan **`PLAN-01`** achieves **`$250,000`** direct-plus-disruption expenditure and **`4 days`** of completion delay (`$140,000` delay penalty), yielding **`$390,000` total modelled project impact**—**`$385,000` lower total modelled impact** than the cheapest direct-expenditure recovery option (`$155,000` direct + `24 days` delay penalty = `$775,000` modelled total). This illustrates why the cheapest purchase-order fix is not automatically the lowest total project cost.

---

## Evaluation & Benchmark Results

All metrics are loaded from [`results/RESULTS.json`](results/RESULTS.json) and executed **100% offline (`$0.00` external API inference cost)** on synthetic truth-first benchmarks and independent hand-authored adversarial fixtures:

| Benchmark Split / Suite | Material Change F1 | 3-State Accuracy *(95% CI)* | False Compliance | Verbatim Evidence | Opt. Gap | Mean Latency |
|---|---|---|---|---|---|---|
| **Final Frozen Untouched (`n=40`, 160 POs)** | **99.04%** | **98.75%** *(95.6%–99.7%)* | **0.00%** | **100.0%** | **0.00%** | **182.9 ms** |
| **Test B v2 Untouched Cross-Domain (`n=20`)** | **100.0%** | **100.0%** *(95.4%–100%)* | **0.00%** | **100.0%** | **0.00%** | **143.6 ms** |
| **Test B Original MEP (`n=20`)** | **100.0%** | **100.0%** *(95.4%–100%)* | **0.00%** | **100.0%** | **0.00%** | **157.3 ms** |
| **Regression Test A (`n=40`, 160 POs)** | **97.87%** | **96.88%** *(92.9%–98.7%)* | **0.00%** | **100.0%** | **0.00%** | **208.7 ms** |

- **Baselines (`Regression Test A`):** `B0 — Text-Only Diff` (`42.48%` Change F1, compliance N/A); `B1 — Propagate Everything` (`25.00%` 3-state accuracy, `100.0%` false-alarm rate); `B2 — Rule-Only` (`83.64%` Change F1); `B4 — LLM-Only` (*Not executed under default offline configuration*).
- **Confidence Calibration (`Test A`, `n=160` commitments):** `Brier = 0.0228`, `ECE = 0.0001` via validation-fitted `ConfidenceCalibrator` ([`models/confidence_calibrator.json`](models/confidence_calibrator.json)).
- **Optimization Portfolio:**
  - *Mixed Portfolio Suite (`n=30`: 6 simple, 18 coupled, 6 infeasible):* CP-SAT achieved **`100.0%` feasible (`24/24`)**, **`100.0%` infeasible rejection (`6/6`)**, and **`0.00%` optimality gap** on feasible instances (`36.16 ms`), compared to `25.0%` feasible for greedy baselines.
  - *Contention Stress Test (`n=25`):* CP-SAT achieved **`100.0%` feasibility / `0.00%` optimality gap** vs. `0.0%` feasible for greedy cheapest/min-delay heuristics.
- **Adversarial Fixtures (`n=8` hand-authored):** **`8/8` (`100%`)** passed (`adv_01`–`adv_08`: unit scoping, AIC-vs-SCCR trap, 1-byte tamper invalidation, incomplete recovery infeasibility, 30-cycle qualifier mismatch, multi-line negative ceilings, conflicting addenda without precedence, unapproved safety waiver rejection).
- **Scalability (`DocumentSnapshot` Store):** `520` POs in `2,536.9 ms` cold / `355.2 ms` warm (`26.6 MB` peak heap); `1,000` POs in `3,906.1 ms` cold / `590.8 ms` warm (`51.1 MB` peak heap), maintaining `100.0%` accuracy and verbatim match rate.

See [`docs/EVALUATION.md`](docs/EVALUATION.md) and [`reports/FINAL_AUDIT.md`](reports/FINAL_AUDIT.md).

---

## Technology Stack

- **Backend & Optimization:** Python 3.11+ (`FastAPI`, `Uvicorn`, `Pydantic v2`, `OR-Tools CP-SAT`, `PuLP`, `NetworkX`, `Pint`, `scikit-learn`, `PyMuPDF`, `python-docx`, `ReportLab`, `SQLite`)
- **Interoperability:** Official Python `mcp` SDK (`stdio`)
- **Frontend:** `React 18`, `TypeScript`, `Vite`, `React Flow (@xyflow/react)`, `Recharts`, `Lucide Icons`
- **Verification & Tooling:** `pytest`, `hypothesis`, `playwright`, `ruff`, `mypy`

---

## Installation & Startup

### Prerequisites

- **Python 3.11+** (verified on Python `3.13.15`)
- **Node.js 18+** & **npm**

### Exact Setup & Launch Commands

**Windows (PowerShell):**

```powershell
# 1. Clone and set up Python environment
git clone https://github.com/Eanshnexus/SpecRipple.git
cd SpecRipple
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# 2. Build the React frontend production bundle
Push-Location frontend
npm.cmd install
npm.cmd run build
Pop-Location

# 3. Start SpecRipple web application & API (Project Meridian ready immediately)
.\.venv\Scripts\python.exe -m uvicorn specripple.api.app:app --host 127.0.0.1 --port 8000
```

**macOS / Linux:**

```bash
git clone https://github.com/Eanshnexus/SpecRipple.git
cd SpecRipple
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"

(cd frontend && npm install && npm run build)

.venv/bin/python -m uvicorn specripple.api.app:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` for the Landing Page (or `http://127.0.0.1:8000/#workspace/overview` to enter the Project Meridian workspace directly). Configuration defaults can be reviewed in [`.env.example`](.env.example).

---

## MCP Configuration & Usage

SpecRipple exposes **9 typed MCP tools** via `specripple.mcp_server`:
`list_projects`, `ingest_project`, `diff_specification`, `assess_impact`, `plan_recovery`, `simulate_recovery`, `analyze_change`, `get_job`, and `export_decision_certificate`.

```powershell
# Run standalone stdio MCP server
.\.venv\Scripts\python.exe -m specripple.mcp_server

# Run local Amber orchestrator simulation against Project Meridian
.\.venv\Scripts\python.exe scripts/amber_simulator.py project-meridian
```

Example MCP client configuration (`stdio`):

```json
{
  "mcpServers": {
    "specripple": {
      "command": ".venv/Scripts/python.exe",
      "args": ["-m", "specripple.mcp_server"]
    }
  }
}
```

*Disclosure: `scripts/amber_simulator.py` provides a local stdio MCP interoperability harness and is not connected to Kaya AI's private production environment.* See [`docs/MCP.md`](docs/MCP.md).

---

## Benchmark Reproduction & Testing

```powershell
# Run static checks and hardcoding audit
.\.venv\Scripts\python.exe -m ruff check src tests scripts
.\.venv\Scripts\python.exe -m mypy src/specripple
.\.venv\Scripts\python.exe scripts/audit_hardcoding.py

# Run complete backend & Playwright browser E2E test suites
.\.venv\Scripts\python.exe -m pytest -v

# Regenerate synthetic dev/val/test/scale datasets and reproduce results/RESULTS.json
.\.venv\Scripts\python.exe scripts/generate_datasets.py
.\.venv\Scripts\python.exe scripts/run_evaluation.py
```

---

## Repository Structure

```text
SpecRipple/
├── src/specripple/            # Core Python backend, specialists, CP-SAT, MCP server, API
├── frontend/                  # React + TypeScript Copper & Ink UI (Landing + 11 modules)
├── datasets/                  # Manifest + included Project Meridian synthetic sample
├── benchmarks/ground_truth/   # Sample ground truth (full synthetic splits generated on demand)
├── results/                   # Canonical RESULTS.json benchmark output and generated charts
├── reports/                   # Technical audits & refreshed UI screenshots (reports/screenshots/)
├── docs/                      # Architecture, API, MCP, Evaluation, Data, Limitations docs
├── scripts/                   # Demo CLI, Amber MCP simulator, dataset gen, eval, screenshot scripts
├── submission/                # Final pitch deck (PPTX), Decision Certificate (PDF/JSON), DEVPOST.md
├── tests/                     # Unit, integration, property-based, hardening, and Playwright E2E tests
├── models/                    # Validation-fitted confidence calibrator parameters
├── DECISIONS.md               # Architecture and modeling decision log
├── RELEASE_REPORT.md          # Engineering release & benchmark handover summary
├── SOURCES.md                 # Public standards terminology sources & synthetic disclosures
└── LICENSE                    # MIT License
```

---

## AI Models, Cost & Limitations

- **Default Runtime Models (`$0.00` external API cost):** Completely offline deterministic regex/PDF parsing (`PyMuPDF`, `python-docx`), TF-IDF cosine alignment + Logistic calibration (`scikit-learn`), Pint physical unit conversions, NetworkX CPM scheduling, and OR-Tools CP-SAT optimization.
- **Optional Cloud LLM Fallback (Disabled):** An optional adapter gated behind `SPECRIPPLE_ENABLE_LLM=true` (`gemini-2.5-flash`) exists for unusual narrative clauses and requires a user-supplied `GEMINI_API_KEY`; default runs make zero outbound LLM calls.
- **Development Attribution:** AI coding assistance was used during autonomous engineering and UI iteration of this repository; development-time AI assistance costs are separate from the `$0.00` offline execution cost of the software itself.
- **Limitations:** Parses digital PDF/DOCX/TXT/CSV/JSON documents only (no raster image OCR or CAD drawings); benchmark scores and Project Meridian scenarios are synthetic; **Decision Certificates are engineering/procurement decision aids, not formal Professional Engineer (PE) sign-offs**. See [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md).

---

## Competition & Submission Artifacts

- **Event:** Kaya AI Grand Challenge — The Dawn of Superintelligence
- **Track & Division:** Track 03 — Vertical Agents (Amber sub-agents) · Students Division
- **Team Members:** `[Member 1 Name — Institution]`, `[Member 2 Name — Institution]`
- **Deliverables:**
  - Pitch Deck: [`submission/SpecRipple_Final_Pitch_Deck.pptx`](submission/SpecRipple_Final_Pitch_Deck.pptx) *(PDF export `SpecRipple_Final_Pitch_Deck.pdf` pending manual PowerPoint export)*
  - Decision Certificate Sample: [`submission/project-meridian_decision_certificate.pdf`](submission/project-meridian_decision_certificate.pdf) & [JSON](submission/project-meridian_decision_certificate.json)
  - Devpost Summary & Release Report: [`submission/DEVPOST.md`](submission/DEVPOST.md) & [`RELEASE_REPORT.md`](RELEASE_REPORT.md)
  - Demonstration Video (`< 5 min`): Local rendered asset (`submission/SpecRipple_Final_Demo.mp4`, excluded from Git history; hosted Devpost/GitHub Release URL `[PENDING_HOSTED_VIDEO_URL]`)

---

## License

Released under the **MIT License** — see [`LICENSE`](LICENSE).
