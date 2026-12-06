# MCP Server & Amber Integration (`docs/MCP.md`)

SpecRipple exposes a genuine Model Context Protocol (MCP) server built with the official Python `mcp` SDK (`mcp.server.mcpserver.MCPServer`) in `src/specripple/mcp_server.py`.

## Starting the MCP Server

```bash
.venv/Scripts/python.exe -m specripple.mcp_server
```

Transport: `stdio` (JSON-RPC over stdin/stdout).

## Exposed MCP Tools

1. `list_projects()` — Discover available projects.
2. `ingest_project(project_id_or_path)` — Ingest documents and return SHA-256 verified metadata.
3. `diff_specification(project_id_or_path)` — Run **Delta Intelligence** (`DeltaIntelligenceOutput`).
4. `assess_impact(project_id_or_path, delta_output=None)` — Run **Impact Intelligence** (`ImpactIntelligenceOutput`). Composes directly with `diff_specification`.
5. `plan_recovery(project_id_or_path, impact_output=None)` — Run **Recovery Intelligence** (`RecoveryIntelligenceOutput`). Composes directly with `assess_impact`.
6. `simulate_recovery(project_id, daily_delay_cost_cents=..., budget_cap_cents=..., disabled_action_ids=..., ...)` — Run counterfactual recovery re-optimization.
7. `analyze_change(project_id_or_path, force_rerun=False)` — Run full idempotent, checkpointed SQLite job.
8. `get_job(job_id)` — Query persisted job status and stage checkpoints across process restarts.
9. `export_decision_certificate(project_id_or_path)` — Export machine-readable + PDF-ready **Procurement Change Decision Certificate** summary.

## Amber Integration Simulator

Run `scripts/amber_simulator.py` to verify live MCP stdio interoperability (tool discovery across all 9 tools, specialist chaining, counterfactual simulation, and structured `is_error` error handling for missing projects):

```bash
.venv/Scripts/python.exe scripts/amber_simulator.py project-meridian
```

*Disclosure:* `amber_simulator.py` is a local integration simulator demonstrating how Kaya's Amber orchestrator can discover and compose SpecRipple's MCP tools. It does not connect to Kaya's private production infrastructure.
