"""Phase 5 integration, MCP client, persistent job, REST API, and metamorphic tests."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import settings as hyp_settings
from hypothesis import strategies as st
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from specripple.api.app import create_app
from specripple.config import Settings
from specripple.datagen.renderers import render_world_to_disk
from specripple.datagen.world import generate_truth_world
from specripple.extraction.units import quantities_equivalent
from specripple.pipeline import SpecRippleService


def test_mcp_stdio_client_end_to_end() -> None:
    async def _run() -> None:
        root = Path(__file__).resolve().parents[1]
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "specripple.mcp_server"],
            cwd=str(root),
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                names = {t.name for t in tools.tools}
                assert {
                    "ingest_project",
                    "diff_specification",
                    "assess_impact",
                    "plan_recovery",
                    "simulate_recovery",
                    "analyze_change",
                    "get_job",
                }.issubset(names)

                d_res = await session.call_tool("diff_specification", {"project_id_or_path": "project-meridian"})
                delta = json.loads(d_res.content[0].text)
                assert delta["summary"]["material"] >= 2

                i_res = await session.call_tool(
                    "assess_impact",
                    {"project_id_or_path": "project-meridian", "delta_output": delta},
                )
                impact = json.loads(i_res.content[0].text)
                assert impact["summary"]["violated_commitments"] == 1
                assert impact["summary"]["satisfied_commitments"] == 2
                assert impact["summary"]["unresolved_commitments"] == 2

                r_res = await session.call_tool(
                    "plan_recovery",
                    {"project_id_or_path": "project-meridian", "impact_output": impact},
                )
                recovery = json.loads(r_res.content[0].text)
                assert recovery["status"] == "OPTIMAL"
                assert len(recovery["pareto_frontier"]) >= 3

    asyncio.run(_run())


def test_persistent_job_idempotency_and_checkpoint_resume(tmp_path: Path) -> None:
    cfg = Settings.load(root_dir=tmp_path)
    # Render a project inside tmp_path/datasets/samples
    w = generate_truth_world("job-test-proj", seed=10010, split="samples", domain_group="electrical")
    render_world_to_disk(w, tmp_path / "datasets", tmp_path / "gt")

    svc = SpecRippleService(cfg)
    job1 = svc.analyze_change("job-test-proj")
    assert job1.status == "COMPLETED"
    # Second call with identical inputs returns same job idempotently
    job2 = svc.analyze_change("job-test-proj")
    assert job2.job_id == job1.job_id

    # Simulate interrupted job after delta completed: resume finishes without duplicating delta
    interrupted, _ = svc.job_store.create_or_get_job("job-test-proj", "manual-interrupt-key")
    svc.job_store.update_stage(
        interrupted.job_id,
        "ingest",
        "COMPLETED",
        "Done",
    )
    svc.job_store.update_stage(
        interrupted.job_id,
        "delta",
        "COMPLETED",
        "Cached delta checkpoint",
        delta_result=job1.delta_result,
    )
    resumed = svc.resume_job(interrupted.job_id)
    assert resumed.status == "COMPLETED"
    delta_stage = next(s for s in resumed.stages if s.stage == "delta")
    assert delta_stage.message == "Cached delta checkpoint"
    assert resumed.recovery_result is not None


def test_rest_api_full_flow_and_byod_upload(tmp_path: Path) -> None:
    cfg = Settings.load(root_dir=tmp_path)
    w = generate_truth_world("api-proj", seed=10011, split="samples", domain_group="electrical")
    render_world_to_disk(w, tmp_path / "datasets", tmp_path / "gt")

    app = create_app(cfg)
    client = TestClient(app)

    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["offline_mode"] is True

    projs = client.get("/api/projects").json()["projects"]
    assert any(p["project_id"] == "api-proj" for p in projs)

    ana = client.post("/api/projects/api-proj/analyze")
    assert ana.status_code == 200
    job_data = ana.json()
    assert job_data["status"] == "COMPLETED"

    # Counterfactual simulation
    sim = client.post(
        "/api/projects/api-proj/simulate",
        json={"project_id": "api-proj", "budget_cap_cents": 500_000},
    )
    assert sim.status_code == 200
    assert sim.json()["status"] == "INFEASIBLE"

    # Human review persistence
    rev = client.post(
        "/api/projects/api-proj/reviews",
        json={
            "item_id": "RFI-001",
            "item_type": "RFI",
            "decision": "RFI_SENT_AUTHORIZED",
            "reviewer_name": "Lead Buyer",
            "notes": "Sent to supplier after review",
        },
    )
    assert rev.status_code == 200
    revs = client.get("/api/projects/api-proj/reviews").json()["reviews"]
    assert len(revs) == 1
    assert revs[0]["decision"] == "RFI_SENT_AUTHORIZED"

    # BYOD text upload
    up = client.post(
        "/api/upload",
        data={
            "project_name": "User Custom Substation",
            "budget_cap_cents": 25000000,
            "daily_delay_cost_cents": 1500000,
        },
        files=[
            (
                "files",
                (
                    "spec_rev1.txt",
                    b"2.1.3 Short-Circuit Current Rating (SCCR): Equipment shall be not less than 50 kA.\n",
                    "text/plain",
                ),
            ),
            (
                "files",
                (
                    "spec_rev2.txt",
                    b"2.1.3 Short-Circuit Current Rating (SCCR): Equipment shall be not less than 65 kA.\n",
                    "text/plain",
                ),
            ),
        ],
    )
    assert up.status_code == 200
    up_json = up.json()
    assert up_json["job"]["status"] == "COMPLETED"
    assert len(up_json["missing_warnings"]) >= 1
    assert up_json["job"]["delta_result"]["summary"]["material"] >= 1


@given(kv=st.floats(min_value=0.1, max_value=100.0, allow_nan=False, allow_infinity=False))
@hyp_settings(max_examples=25)
def test_metamorphic_unit_equivalence(kv: float) -> None:
    """Changing voltage/current into equivalent units preserves physical equivalence."""
    assert quantities_equivalent(kv, "kV", kv * 1000.0, "V", "nominal_voltage")
    assert quantities_equivalent(kv, "kA", kv * 1000.0, "A", "short_circuit_current_rating")
