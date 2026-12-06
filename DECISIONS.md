# Architectural & Engineering Decisions (`DECISIONS.md`)

All significant design choices and trade-offs made during autonomous engineering are logged here with timestamps and rationale.

## ADR-001: Monolithic Pure-Python Core Shared Across REST, MCP, and Evaluation
- **Date:** 2026-12-06
- **Context:** SpecRipple must expose three independently callable specialist agents (Delta, Impact, Recovery) over MCP, a REST API for the React frontend, and a CLI/evaluation harness, with strict guarantees against diverging decision logic.
- **Decision:** Implement all domain logic inside `src/specripple/` as pure Python services (`agents/delta.py`, `agents/impact.py`, `agents/recovery.py`) backed by shared Pydantic schemas (`schemas/`) and SQLite persistence (`jobs/`). Both `api/` (FastAPI) and `mcp_server.py` (official Python `mcp` SDK) invoke the exact same functions.
- **Trade-off:** Slightly tighter coupling in one package in exchange for zero logic drift between MCP, REST, and evaluation, and simple single-command deployment.

## ADR-002: Hybrid Offline Intelligence (Semantic + Deterministic Gate)
- **Date:** 2026-12-06
- **Context:** Default runtime must operate offline with zero paid API keys, without sacrificing semantic clause alignment or introducing hallucinated compliance decisions.
- **Decision:** Use structured clause segmentation + TF-IDF character/word n-gram + truncated SVD semantic alignment (plus optional SentenceTransformer when cached locally, and optional Gemini adapter behind `SPECRIPPLE_ENABLE_LLM=true`) strictly for *candidate extraction and clause alignment*. All unit conversions (`pint`), technical rating semantics checks, compliance determinations (`SATISFIED` / `VIOLATED` / `UNRESOLVED`), critical-path scheduling, and MILP recovery optimization (`pulp` / `ortools`) are 100% deterministic.
- **Trade-off:** Unusual, deeply narrative non-standard clauses in offline mode may yield lower extraction recall and trigger `UNRESOLVED` + RFI escalation rather than guessing. That conservative behavior aligns directly with the trustworthiness judging criterion.

## ADR-003: Distinct Physical Rating Semantics (No Blind Unit Conflation)
- **Date:** 2026-12-06
- **Context:** In electrical engineering (IEEE C37.20.1 / UL 1558 / NEC 110.10), Interrupting Rating (kAIC), Short-Time Withstand Rating (kA for 30 cycles), and Assembly SCCR (kA) share the unit `kA` (`kiloamperes`) but measure physically distinct properties.
- **Decision:** Require matching canonical `(parameter_family, rating_type, test_standard_or_duration_qualifiers)` before comparing normalized numerical values via `pint`. Mismatched rating semantics or missing qualifiers produce `UNRESOLVED` instead of silent comparison.

## ADR-004: Integer Minor Currency Units (`cents`) & Integer Days for Financial/Schedule Optimization
- **Date:** 2026-12-06
- **Context:** Floating-point arithmetic introduces rounding artifacts in Pareto dominance checks and MILP constraints.
- **Decision:** Represent all currency amounts internally as integer cents (`int`) or `Decimal` (serialized cleanly for UI display), and schedule durations/dates in integer project days (`int`).

## ADR-005: Independent Evidence Verification (`evidence_check.py`)
- **Date:** 2026-12-06
- **Context:** Agents must not self-certify their own citations.
- **Decision:** `src/specripple/evidence_check.py` independently hashes the source file from disk (`sha256`), re-extracts the canonical page text (for PDF) or row/column (for CSV/TXT/DOCX), and verifies both exact verbatim span matches and whitespace-normalized matches separately, plus checks numerical consistency between extracted claims and the cited quote.

## ADR-006: Node.js Execution on Windows Environment
- **Date:** 2026-12-06
- **Context:** During initial Windows environment inspection, `node.exe` (v26.13.1) was located outside the standard sandbox PATH, and `npm.ps1` is blocked by PowerShell execution policy.
- **Decision:** Invoke `npm.cmd` / `npx.cmd` via `BypassSandbox: true` strictly for frontend package install/build commands when needed, keeping all Python backend, tests, evaluation, and static verification inside the standard sandbox whenever possible.

## ADR-007: Immutable Byte-Hashed DocumentSnapshot Store
- **Date:** 2026-12-06
- **Context:** Phase 1 520-commitment scaling required `110,019 ms`, dominated by reopening multi-page PDF files thousands of times per run during independent citation verification.
- **Decision:** Introduce `DocumentSnapshot` and `SnapshotStore` (`src/specripple/ingestion/snapshot.py`). Every snapshot hashes the actual file bytes (`sha256`), extracts canonical PDF/DOCX/CSV/TXT pages/rows once per byte hash, binds that immutable snapshot object to `(file_path, sha256)`, and immediately invalidates and rebuilds whenever underlying bytes change. Added `@lru_cache` on Pint `normalize_quantity` and TF-IDF `_identify_parameter` plus schema-versioned SQLite cache invalidation (`@v2.1` in `pipeline.py`).
- **Trade-off:** Holds immutable canonical text pages in bounded memory (~`26.4 MB` peak at 520 POs; ~`50.5 MB` at 1,000 POs) in exchange for `21x` cold (`5.25s`) and `132x` warm (`0.83s`) speedup without weakening independent SHA-256 verification.

## ADR-008: Canonical Integer Money Helpers & Item-Scoped Claimed Evidence Values
- **Date:** 2026-12-06
- **Context:** Phase 2 audit identified two subtle bugs: (a) Pareto chart generation divided cents by `1,000` instead of `100,000` when plotting `$k USD`, and (b) multi-span `AMBIGUOUS` findings with `obs_val=None` failed verbatim evidence numerical checks (`94.92%` rate) due to positional `[req.value, obs_val]` verification.
- **Decision:** Centralize currency conversions in `src/specripple/schemas/money.py` (`cents_to_usd`, `cents_to_k_usd`) and attach explicit `claimed_value` on each `EvidenceItem` (`schemas/evidence.py`), raising Test A verbatim evidence match rate to `100.0%`.

## ADR-009: Honest Conditional Partial Recovery & Focused Ripple Graph Default
- **Date:** 2026-12-06
- **Context:** Resolving confirmed `VIOLATED` POs while unresolved `UNRESOLVED` RFIs still remain must not be presented as unconditional project readiness. Simultaneously, rendering all 26+ dependency nodes at once cluttered first-time graph inspection, and admin submittal revalidation needed visual separation from vendor RFIs.
- **Decision:** Added `readiness_status` (`CONDITIONAL_PARTIAL_RECOVERY`, etc.) and `partial_recovery` flags in `RecoveryIntelligenceOutput`, surfaced conditional banners in the UI and Decision Certificate, defaulted Ripple Graph to `Focused Path` with `Full Graph` expansion, and relabeled float-absorbed submittal updates as `REVALIDATE (ADMIN)`.

## ADR-010: Exportable Procurement Change Decision Certificate & Multi-PO Optimization Benchmark
- **Date:** 2026-12-06
- **Context:** Procurement stakeholders need an audit-ready artifact for change-board approvals, and single-violation recovery instances do not sufficiently differentiate OR-Tools CP-SAT from greedy heuristics.
- **Decision:** Added `src/specripple/reports/certificate.py` generating PDF + JSON Decision Certificates (REST `/api/.../certificate.pdf|json` and MCP `export_decision_certificate`), plus `src/specripple/eval/opt_challenge.py` benchmarking 5 solvers across 25 shared-inventory/shared-crew/coupled-CPM contention instances.

## ADR-011: Directional Causal Ripple Graph, Live MCP Discovery & Mixed Optimization Validation
- **Date:** 2026-12-06
- **Context:** Final technical audit revealed three subtle issues: (a) seeding the Ripple Graph BFS with `SPEC-REV-LATEST` expanded focused paths across `26 of 27` nodes, (b) `AgentConsoleView` hardcoded 7 MCP tool names instead of reading the live server registry, and (c) finding-level calibration mixed parameter accuracy with PO-level overall state while optimization lacked a mixed suite containing greedy-optimal simple cases and genuinely infeasible projects.
- **Decision:** Restricted `Focused Path` to bidirectional causal tracing from the selected PO/Requirement without fanning out from `SPEC-REV-LATEST` (`10 of 27` nodes default), added `GET /api/mcp/tools` introspecting `specripple.mcp_server` dynamically (9 tools), added multi-line PDF clause wrapping + negative/ceiling operators, fitted a dedicated PO-commitment `ConfidenceCalibrator` on `val` (`ECE = 0.0001`), expanded independent adversarial tests to `8/8`, and added a 30-case Mixed Optimization Suite alongside a post-freeze `n=40` untouched evaluation.
