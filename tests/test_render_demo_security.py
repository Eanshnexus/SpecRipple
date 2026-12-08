"""Security, isolation, and functionality tests for restricted public demo mode."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from specripple.api.app import create_app
from specripple.config import Settings


def _demo_client(tmp_path: Path, **env_overrides: object) -> TestClient:
    cfg = Settings(
        root_dir=Path(__file__).resolve().parents[1],
        db_path=tmp_path / "demo.db",
        projects_dir=tmp_path / "projects",
        host="0.0.0.0",
        port=8000,
        max_upload_bytes=1024 * 1024,
        enable_llm=False,
        gemini_api_key="",
        llm_model="gemini-2.5-flash",
        public_demo_mode=True,
        allowed_origins=(),
        max_json_body_bytes=int(env_overrides.get("max_json_body_bytes", 256 * 1024)),
        rate_limit_rpm=int(env_overrides.get("rate_limit_rpm", 60)),
        compute_rate_limit_rpm=int(env_overrides.get("compute_rate_limit_rpm", 15)),
        max_concurrent_computes=int(env_overrides.get("max_concurrent_computes", 2)),
        compute_timeout_sec=float(env_overrides.get("compute_timeout_sec", 15.0)),
    )
    return TestClient(create_app(cfg), raise_server_exceptions=False)


def test_settings_hard_disables_llm_and_secrets_in_public_demo(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("SPECRIPPLE_PUBLIC_DEMO_MODE", "true")
    monkeypatch.setenv("SPECRIPPLE_ENABLE_LLM", "true")
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyFakeKeyForSecurityVerificationTestOnly123")
    monkeypatch.delenv("SPECRIPPLE_DB_PATH", raising=False)

    cfg = Settings.load(root_dir=tmp_path)
    assert cfg.public_demo_mode is True
    assert cfg.enable_llm is False
    assert cfg.gemini_api_key == ""
    assert cfg.allowed_origins == ()
    assert cfg.db_path.name == "specripple_demo.db"


def test_public_demo_security_restrictions_and_headers(tmp_path: Path) -> None:
    with _demo_client(tmp_path) as client:
        # Health endpoint works and advertises restricted public demo mode
        h = client.get("/api/health")
        assert h.status_code == 200
        assert h.json()["public_demo_mode"] is True
        assert h.json()["offline_mode"] is True
        assert h.json()["uploads_enabled"] is False
        assert h.headers["x-content-type-options"] == "nosniff"
        assert h.headers["x-frame-options"] == "DENY"
        assert h.headers["cache-control"] == "no-store"

        # Swagger / OpenAPI debug docs disabled
        assert client.get("/docs").status_code == 404
        assert client.get("/redoc").status_code == 404
        assert client.get("/openapi.json").status_code == 404

        # Only synthetic project-meridian is listed and accessible
        projs = client.get("/api/projects").json()["projects"]
        assert [p["project_id"] for p in projs] == ["project-meridian"]

        # Arbitrary paths or non-meridian project IDs blocked with 403/404
        assert client.get("/api/projects/other-project").status_code == 403
        assert client.get("/api/projects/%2e%2e").status_code == 403
        assert client.get("/api/projects/..").status_code in (403, 404)
        assert client.post("/api/projects/other-project/analyze").status_code == 403

        # Internal project_dir path redacted from API response
        detail = client.get("/api/projects/project-meridian")
        assert detail.status_code == 200
        assert detail.json()["project_dir"] == "project-meridian"

        # Document upload blocked at backend
        up = client.post(
            "/api/upload",
            data={"project_name": "Evil"},
            files={"files": ("test.txt", b"hello", "text/plain")},
        )
        assert up.status_code == 403

        # Raw file download blocked, MCP runtime introspection blocked
        assert client.get("/api/projects/project-meridian/documents/spec_rev2.pdf?raw=true").status_code == 403
        assert client.get("/api/mcp/tools").status_code == 403

        # Human reviews are ephemeral and never leak across requests/visitors
        rev = client.post(
            "/api/projects/project-meridian/reviews",
            json={
                "item_id": "RFI-001",
                "item_type": "RFI",
                "decision": "ACKNOWLEDGED",
                "reviewer_name": "Visitor A",
                "notes": "Transient note",
            },
        )
        assert rev.status_code == 200
        assert rev.json()["updated_at"] == "session-ephemeral"
        assert client.get("/api/projects/project-meridian/reviews").json()["reviews"] == []


def test_public_demo_core_meridian_workflow_and_exports_work(tmp_path: Path) -> None:
    with _demo_client(tmp_path) as client:
        # Full analysis, simulation, canonical document viewer, and PDF/JSON certificates stay operational
        job = client.post("/api/projects/project-meridian/analyze?force_rerun=true")
        assert job.status_code == 200
        jdata = job.json()
        assert jdata["status"] == "COMPLETED"
        assert jdata["impact_result"]["summary"]["violated_commitments"] == 1
        assert jdata["impact_result"]["summary"]["satisfied_commitments"] == 2
        assert jdata["impact_result"]["summary"]["unresolved_commitments"] == 2

        sim = client.post(
            "/api/projects/project-meridian/simulate",
            json={"project_id": "project-meridian", "budget_cap_cents": 30000000, "daily_delay_cost_cents": 3500000},
        )
        assert sim.status_code == 200
        assert len(sim.json()["pareto_frontier"]) >= 1

        doc = client.get("/api/projects/project-meridian/documents/addendum_01.pdf?page=1")
        assert doc.status_code == 200
        assert "2.1.5" in doc.json()["text"]

        cert_json = client.get("/api/projects/project-meridian/certificate.json")
        assert cert_json.status_code == 200
        assert cert_json.json()["project"]["project_id"] == "project-meridian"

        cert_pdf = client.get("/api/projects/project-meridian/certificate.pdf")
        assert cert_pdf.status_code == 200
        assert cert_pdf.content.startswith(b"%PDF")


def test_public_demo_payload_size_and_rate_limiting(tmp_path: Path) -> None:
    with _demo_client(tmp_path, max_json_body_bytes=512, rate_limit_rpm=3, compute_rate_limit_rpm=2) as client:
        oversized = {"project_id": "project-meridian", "disabled_action_ids": ["X" * 1000]}
        r_big = client.post("/api/projects/project-meridian/simulate", json=oversized)
        assert r_big.status_code == 413

        assert client.post("/api/projects/project-meridian/analyze").status_code == 200
        assert client.post("/api/projects/project-meridian/analyze").status_code == 200
        assert client.post("/api/projects/project-meridian/analyze").status_code == 429
        # Health checks remain exempt from rate limits
        assert client.get("/api/health").status_code == 200


def test_public_demo_serves_built_frontend_via_env_root_dir(monkeypatch, tmp_path: Path) -> None:
    worktree_root = Path(__file__).resolve().parents[1]
    dist_index = worktree_root / "frontend" / "dist" / "index.html"
    if not dist_index.is_file():
        return
    monkeypatch.setenv("SPECRIPPLE_ROOT_DIR", str(worktree_root))
    monkeypatch.setenv("SPECRIPPLE_PUBLIC_DEMO_MODE", "true")
    monkeypatch.setenv("SPECRIPPLE_DB_PATH", str(tmp_path / "env_root_demo.db"))
    cfg = Settings.load()
    assert cfg.root_dir == worktree_root.resolve()
    with TestClient(create_app(cfg), raise_server_exceptions=False) as client:
        root_resp = client.get("/")
        assert root_resp.status_code == 200
        assert "text/html" in root_resp.headers["content-type"]
        assert '<div id="root"></div>' in root_resp.text
        assert client.head("/").status_code == 200
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/benchmarks").status_code == 200
