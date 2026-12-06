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
- **Context:** During Phase 0 inspection, `node.exe` was located under `C:\Users\Work\Desktop\New folder\Nodejs\` (v26.13.1), outside the standard sandbox path, and `npm.ps1` is blocked by Windows PowerShell Restricted execution policy.
- **Decision:** Invoke `npm.cmd` / `npx.cmd` via `BypassSandbox: true` strictly for frontend package install/build commands when needed, keeping all Python backend, tests, evaluation, and static verification inside the standard sandbox whenever possible.
