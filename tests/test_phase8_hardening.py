"""Phase 2 hardening tests: snapshots, financial consistency, opt challenge, certificate, MCP restart, and BYOD."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from specripple.api.app import create_app
from specripple.config import Settings
from specripple.datagen.renderers import render_world_to_disk
from specripple.datagen.world import generate_truth_world
from specripple.eval.adversarial import run_independent_adversarial_suite
from specripple.eval.opt_challenge import evaluate_mixed_optimization_suite, evaluate_optimization_challenge
from specripple.evidence_check import compute_file_sha256, verify_evidence_item
from specripple.extraction.spec_parser import extract_requirements_from_document
from specripple.ingestion.snapshot import SnapshotStore
from specripple.pipeline import SpecRippleService
from specripple.schemas.evidence import EvidenceItem
from specripple.schemas.money import cents_to_k_usd, cents_to_usd, format_usd


def test_snapshot_store_invalidates_on_byte_modification(tmp_path: Path) -> None:
    store = SnapshotStore()
    doc = tmp_path / "spec.txt"
    doc.write_text("2.1.3 Short-Circuit Current Rating: 65 kA\n", encoding="utf-8")
    h1 = compute_file_sha256(doc)

    ev = EvidenceItem(
        document_id="d1",
        filename="spec.txt",
        page=1,
        quote="2.1.3 Short-Circuit Current Rating: 65 kA",
        document_hash=h1,
        claimed_value=65.0,
    )
    res1 = verify_evidence_item(ev, 0, tmp_path, snapshot_store=store)
    assert res1.status == "verified_verbatim"
    assert store.size() == 1

    # Alter 1 byte on disk: snapshot must invalidate and catch hash mismatch
    doc.write_text("2.1.3 Short-Circuit Current Rating: 50 kA\n", encoding="utf-8")
    res_tampered = verify_evidence_item(ev, 0, tmp_path, snapshot_store=store)
    assert res_tampered.status == "mismatch"
    assert res_tampered.hash_matches is False


def test_financial_conversion_consistency() -> None:
    cents = 25_000_000  # $250,000.00
    assert cents_to_usd(cents) == 250_000.0
    assert cents_to_k_usd(cents) == 250.0
    assert format_usd(cents) == "$250,000.00"


def test_optimization_challenge_cpsat_beats_greedy() -> None:
    summary = evaluate_optimization_challenge(n_cases=10)
    by_name = {s["name"]: s for s in summary["solvers"]}
    cp = by_name["specripple_cpsat"]
    greedy = by_name["greedy_cheapest"]
    assert cp["feasibility_rate"] == 1.0
    assert cp["constraint_violation_rate"] == 0.0
    assert cp["mean_optimality_gap_pct"] == 0.0
    assert greedy["constraint_violation_rate"] > 0.0 or (greedy["mean_optimality_gap_pct"] or 0.0) > 0.0


def test_independent_adversarial_suite(tmp_path: Path) -> None:
    res = run_independent_adversarial_suite(tmp_path)
    assert res["passed"] == res["total_fixtures"]


def test_decision_certificate_pdf_and_json_consistency(tmp_path: Path) -> None:
    cfg = Settings.load(root_dir=tmp_path)
    w = generate_truth_world(
        "cert-proj", seed=20261206, split="samples", domain_group="electrical", preset="flagship_dc", num_commitments=5
    )
    render_world_to_disk(w, tmp_path / "datasets", tmp_path / "gt")

    app = create_app(cfg)
    client = TestClient(app)

    j_resp = client.get("/api/projects/cert-proj/certificate.json")
    assert j_resp.status_code == 200
    cert = j_resp.json()
    assert cert["project"]["project_id"] == "cert-proj"
    assert "NOT FORMAL ENGINEERING CERTIFICATION" in cert["disclaimer"]
    assert cert["schedule_and_recovery"]["partial_recovery"] is True
    assert cert["schedule_and_recovery"]["readiness_status"] == "CONDITIONAL_PARTIAL_RECOVERY"

    p_resp = client.get("/api/projects/cert-proj/certificate.pdf")
    assert p_resp.status_code == 200
    assert p_resp.headers["content-type"] == "application/pdf"
    with pymupdf.open(stream=p_resp.content, filetype="pdf") as pdf:
        full_text = "\n".join(page.get_text("text") for page in pdf)
    assert "DECISION CERTIFICATE" in full_text.replace("\n", " ")
    assert "$250,000.00" in full_text
    assert cert["project"]["assessment_job_id"] in full_text


def test_cross_process_sqlite_restart_recovery_and_mcp_errors(tmp_path: Path) -> None:
    cfg = Settings.load(root_dir=tmp_path)
    w = generate_truth_world("restart-proj", seed=10025, split="samples", domain_group="electrical")
    render_world_to_disk(w, tmp_path / "datasets", tmp_path / "gt")

    # Process 1 creates job and completes ingest + delta, then "crashes"
    svc1 = SpecRippleService(cfg)
    bundle, _, _ = svc1.ingest_project("restart-proj")
    delta_out = svc1.diff_specification("restart-proj")
    job, _ = svc1.job_store.create_or_get_job(bundle.project_id, "restart-key-1")
    svc1.job_store.update_stage(job.job_id, "ingest", "COMPLETED", "Process 1 ingested")
    svc1.job_store.update_stage(
        job.job_id, "delta", "COMPLETED", "Process 1 delta checkpoint", delta_result=delta_out.model_dump()
    )

    # Process 2 (fresh SpecRippleService pointing at same SQLite DB) resumes without duplicating delta
    svc2 = SpecRippleService(cfg)
    resumed = svc2.resume_job(job.job_id)
    assert resumed.status == "COMPLETED"
    delta_stage = next(s for s in resumed.stages if s.stage == "delta")
    assert delta_stage.message == "Process 1 delta checkpoint"
    assert resumed.recovery_result is not None

    # MCP error handling & export_decision_certificate tool
    async def _mcp_check() -> None:
        root = Path(__file__).resolve().parents[1]
        params = StdioServerParameters(command=sys.executable, args=["-m", "specripple.mcp_server"], cwd=str(root))
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = {t.name for t in (await session.list_tools()).tools}
                assert "export_decision_certificate" in tools
                cert_res = await session.call_tool(
                    "export_decision_certificate", {"project_id_or_path": "project-meridian"}
                )
                cert_data = json.loads(cert_res.content[0].text)
                assert cert_data["project"]["project_id"] == "project-meridian"

                # Missing project returns structured MCP error rather than crashing server
                err_res = await session.call_tool("ingest_project", {"project_id_or_path": "nonexistent-project-xyz"})
                assert err_res.is_error or "not found" in err_res.content[0].text.lower()

    asyncio.run(_mcp_check())


def test_mixed_optimization_suite_and_infeasibility_detection() -> None:
    res = evaluate_mixed_optimization_suite(n_cases=15)
    by_name = {s["name"]: s for s in res["solvers"]}
    cp = by_name["specripple_cpsat"]
    assert cp["feasible_subset_feasibility_rate"] == 1.0
    assert cp["infeasible_detection_rate"] == 1.0
    assert cp["mean_opt_gap_on_feasible_pct"] == 0.0


def test_mcp_tools_endpoint_lists_all_nine_live_tools(tmp_path: Path) -> None:
    app = create_app(Settings.load(root_dir=tmp_path))
    client = TestClient(app)
    resp = client.get("/api/mcp/tools")
    assert resp.status_code == 200
    data = resp.json()
    names = {t["name"] for t in data["tools"]}
    expected = {
        "list_projects",
        "ingest_project",
        "diff_specification",
        "assess_impact",
        "plan_recovery",
        "simulate_recovery",
        "analyze_change",
        "get_job",
        "export_decision_certificate",
    }
    assert expected.issubset(names)
    assert data["tool_count"] >= 9


def test_multiline_wrapped_pdf_clauses_preserve_verbatim_evidence(tmp_path: Path) -> None:
    w = generate_truth_world("wrap-check", seed=95_001, split="test_a", domain_group="electrical")
    render_world_to_disk(w, tmp_path / "datasets", tmp_path / "gt")
    pdir = tmp_path / "datasets" / "test_a" / "wrap-check"
    rev2 = pdir / "documents" / "spec_rev2.pdf"
    reqs = extract_requirements_from_document(rev2, "d2", "2.0")
    assert any(r.parameter == "short_circuit_current_rating" and r.value is not None for r in reqs)
    for r in reqs:
        ver = verify_evidence_item(r.source_span, 0, pdir)
        assert ver.status == "verified_verbatim", f"Wrapped clause failed verbatim verify: {r.source_span.quote}"
