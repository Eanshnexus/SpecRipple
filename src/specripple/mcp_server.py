"""Official Python MCP Server exposing SpecRipple's three specialist agents."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from specripple.pipeline import SpecRippleService
from specripple.reports.certificate import build_decision_certificate_json
from specripple.schemas.impact import ImpactIntelligenceOutput
from specripple.schemas.recovery import CounterfactualRequest
from specripple.schemas.requirements import DeltaIntelligenceOutput

mcp = MCPServer("specripple-procurement-intelligence")
_service = SpecRippleService()


@mcp.tool()
def list_projects() -> dict[str, Any]:
    """List available synthetic and uploaded construction procurement projects."""
    return {"projects": _service.list_available_projects()}


@mcp.tool()
def ingest_project(project_id_or_path: str) -> dict[str, Any]:
    """Ingest a construction procurement project directory and verify document hashes."""
    try:
        bundle, _, _ = _service.ingest_project(project_id_or_path)
    except (FileNotFoundError, ValueError) as exc:
        return {"error": str(exc), "project_id_or_path": project_id_or_path}
    return {
        "project_id": bundle.project_id,
        "project_name": bundle.project_name,
        "synthetic": bundle.synthetic,
        "document_count": len(bundle.documents),
        "equipment_count": len(bundle.equipment),
        "purchase_order_count": len(bundle.purchase_orders),
        "documents": [d.model_dump() for d in bundle.documents],
    }


@mcp.tool()
def diff_specification(project_id_or_path: str) -> dict[str, Any]:
    """Delta Intelligence: Extract, normalize, align, and classify specification revisions."""
    out = _service.diff_specification(project_id_or_path)
    return out.model_dump()


@mcp.tool()
def assess_impact(
    project_id_or_path: str,
    delta_output: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Impact Intelligence: Evaluate 3-state compliance, build dependency graph, verify evidence, draft RFIs."""
    parsed_delta = DeltaIntelligenceOutput.model_validate(delta_output) if delta_output else None
    out = _service.assess_impact(project_id_or_path, delta_output=parsed_delta)
    return out.model_dump()


@mcp.tool()
def plan_recovery(
    project_id_or_path: str,
    impact_output: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Recovery Intelligence: Compute constraint-verified Cost-vs-Delay Pareto recovery plans."""
    parsed_impact = ImpactIntelligenceOutput.model_validate(impact_output) if impact_output else None
    out = _service.plan_recovery(project_id_or_path, impact_output=parsed_impact)
    return out.model_dump()


@mcp.tool()
def simulate_recovery(
    project_id: str,
    daily_delay_cost_cents: int | None = None,
    budget_cap_cents: int | None = None,
    disabled_action_ids: list[str] | None = None,
    lead_time_overrides: dict[str, int] | None = None,
    approved_waiver_action_ids: list[str] | None = None,
    installation_deadline_day: int | None = None,
) -> dict[str, Any]:
    """Counterfactual Simulator: Re-run recovery optimizer under hypothetical constraints without mutating records."""
    req = CounterfactualRequest(
        project_id=project_id,
        daily_delay_cost_cents=daily_delay_cost_cents,
        budget_cap_cents=budget_cap_cents,
        disabled_action_ids=disabled_action_ids or [],
        lead_time_overrides=lead_time_overrides or {},
        approved_waiver_action_ids=approved_waiver_action_ids or [],
        installation_deadline_day=installation_deadline_day,
    )
    out = _service.plan_recovery(project_id, counterfactual=req)
    return out.model_dump()


@mcp.tool()
def analyze_change(project_id_or_path: str, force_rerun: bool = False) -> dict[str, Any]:
    """Run full idempotent, checkpointed ECMR workflow (Delta -> Impact -> Recovery) and persist job."""
    job = _service.analyze_change(project_id_or_path, force_rerun=force_rerun)
    return job.model_dump()


@mcp.tool()
def get_job(job_id: str) -> dict[str, Any]:
    """Retrieve persisted job state, stage checkpoints, and intermediate specialist results."""
    job = _service.get_job(job_id)
    if job is None:
        return {"error": f"Job '{job_id}' not found."}
    return job.model_dump()


@mcp.tool()
def export_decision_certificate(project_id_or_path: str) -> dict[str, Any]:
    """Generate machine-readable Procurement Change Decision Certificate JSON from a completed assessment."""
    bundle, _, _ = _service.ingest_project(project_id_or_path)
    job = _service.analyze_change(project_id_or_path)
    return build_decision_certificate_json(bundle, job)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
