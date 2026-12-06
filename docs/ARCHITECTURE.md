# SpecRipple Architecture (`docs/ARCHITECTURE.md`)

## System Overview

SpecRipple implements a monolithic, pure-Python **Evidence-Constrained Minimal Repair (ECMR)** core shared identically across the FastAPI REST server, the official Python MCP Server, and the evaluation harness.

```mermaid
flowchart LR
    Docs["Project Documents<br/>(PDF Specs, Addenda, Datasheets,<br/>PO CSVs, Schedule, Recovery Catalog)"] --> Ingest["Ingestion & Security Layer<br/>(SHA-256, Path/Size Guards)"]
    Ingest --> Delta["Specialist 1: Delta Intelligence<br/>Clause Segmentation + TF-IDF Alignment<br/>+ Pint Unit Norm + Precedence"]
    Delta --> Impact["Specialist 2: Impact Intelligence<br/>Typed Dependency Graph + 3-State Compliance<br/>+ Evidence Checker + Confidence + RFIs"]
    Impact --> EvCheck["Independent Evidence Verifier<br/>(evidence_check.py + DocumentSnapshot:<br/>SHA-256 + Verbatim/Normalized Spans)"]
    Impact --> Recovery["Specialist 3: Recovery Intelligence<br/>CPM Schedule Engine + OR-Tools CP-SAT<br/>Pareto Cost-vs-Delay Optimizer"]
    Ingest --> SQLite["SQLite Job & Review Store<br/>(Idempotency, Checkpoints, RFIs)"]
    Delta --> SQLite
    Impact --> SQLite
    Recovery --> SQLite
    SQLite --> Cert["Decision Certificate Exporter<br/>(PDF + JSON with Disclaimers)"]
    SQLite --> REST["FastAPI REST API<br/>(/api/projects, /simulate, /upload, /certificate)"]
    SQLite --> MCP["Official Python MCP Server<br/>(stdio: 9 tools incl. certificate)"]
    MCP --> Amber["Kaya Amber Simulator<br/>(scripts/amber_simulator.py)"]
    REST --> React["React + TypeScript UI<br/>(Focused Ripple Graph, Gantt, Pareto, Vault)"]
```

## Five-Stage ECMR Pipeline

1. **Stage 1 — Meaningful Change Identification (`agents/delta.py`):** Extracts clauses with canonical page/character spans, normalizes measurements via Pint, aligns clauses using hybrid word/char n-gram TF-IDF + parameter-semantic guards, resolves addenda via explicit precedence rules, and classifies `MATERIAL`, `EQUIVALENT_REWRITE`, `EDITORIAL`, and `AMBIGUOUS` revisions.
2. **Stage 2 — Evidence-Linked Dependency Construction (`ingestion/loader.py`, `agents/impact.py`):** Constructs a typed NetworkX-compatible graph linking `SPECIFICATION → REQUIREMENT → EQUIPMENT → PURCHASE_ORDER → APPROVAL / INVENTORY → DELIVERY → INSTALLATION → MILESTONE` with documented origins on every edge.
3. **Stage 3 — Selective Impact Propagation (`compliance/evaluator.py`, `evidence_check.py`):** Evaluates each commitment deterministically (`SATISFIED`, `VIOLATED`, `UNRESOLVED`), enforces rating-semantic separation (preventing AIC vs. SCCR conflation), independently re-verifies every citation against disk hashes/pages/rows, checks schedule float vs. critical path (`scheduling/cpm.py`), and drafts targeted RFIs for missing or conflicting evidence.
4. **Stage 4 — Evidence-Constrained Recovery (`optimization/solver.py`):** Rejects unapproved safety-critical waivers, over-budget options, and unavailable suppliers with explicit constraint justifications, then jointly models procurement constraints and CPM precedence inside OR-Tools CP-SAT.
5. **Stage 5 — Multi-Objective Pareto Decision Optimization (`agents/recovery.py`):** Runs an epsilon-constraint sweep over delay days to compute the exact non-dominated Cost-vs-Delay Pareto frontier and supports live counterfactual re-optimization without mutating actual project records.
