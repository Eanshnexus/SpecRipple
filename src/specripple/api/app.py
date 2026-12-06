"""FastAPI REST backend sharing identical SpecRippleService core logic with MCP."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from specripple.config import Settings
from specripple.evidence_check import compute_file_sha256, read_canonical_csv_rows, read_canonical_pdf_pages
from specripple.pipeline import SpecRippleService
from specripple.reports.certificate import build_decision_certificate_json, render_decision_certificate_pdf
from specripple.schemas.jobs import HumanReviewUpdate
from specripple.schemas.recovery import CounterfactualRequest


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings.load()
    service = SpecRippleService(cfg)

    app = FastAPI(
        title="SpecRipple API",
        version="0.3.0",
        description="Evidence-Grounded Procurement Change Intelligence REST API",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "offline_mode": not cfg.enable_llm,
            "mcp_server": "specripple-procurement-intelligence",
            "version": "0.3.0",
        }

    @app.get("/api/projects")
    def list_projects() -> dict[str, Any]:
        return {"projects": service.list_available_projects()}

    @app.get("/api/projects/{project_id}")
    def get_project(project_id: str) -> dict[str, Any]:
        try:
            bundle, _, pdir = service.ingest_project(project_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        jobs = service.job_store.list_jobs(bundle.project_id, limit=10)
        reviews = service.list_human_reviews(bundle.project_id)
        return {
            "bundle": bundle.model_dump(),
            "project_dir": str(pdir),
            "jobs": [j.model_dump() for j in jobs],
            "human_reviews": [r.model_dump() for r in reviews],
        }

    @app.post("/api/projects/{project_id}/analyze")
    def analyze_project(project_id: str, force_rerun: bool = False) -> dict[str, Any]:
        try:
            job = service.analyze_change(project_id, force_rerun=force_rerun)
            return job.model_dump()
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/delta")
    def run_delta(project_id: str) -> dict[str, Any]:
        try:
            return service.diff_specification(project_id).model_dump()
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/impact")
    def run_impact(project_id: str) -> dict[str, Any]:
        try:
            return service.assess_impact(project_id).model_dump()
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/recovery")
    def run_recovery(project_id: str) -> dict[str, Any]:
        try:
            return service.plan_recovery(project_id).model_dump()
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/simulate")
    def simulate_recovery(project_id: str, req: CounterfactualRequest) -> dict[str, Any]:
        try:
            eff_req = req.model_copy(update={"project_id": project_id})
            return service.plan_recovery(project_id, counterfactual=eff_req).model_dump()
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str) -> dict[str, Any]:
        job = service.get_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
        return job.model_dump()

    @app.get("/api/projects/{project_id}/documents/{filename}")
    def get_document_content(project_id: str, filename: str, page: int | None = None, raw: bool = False) -> Any:
        try:
            _, fmap, pdir = service.ingest_project(project_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        safe_name = Path(filename).name
        target: Path | None = None
        for cand in [pdir / "documents" / safe_name, pdir / safe_name]:
            resolved = cand.resolve()
            if resolved.is_relative_to(pdir.resolve()) and resolved.is_file():
                target = resolved
                break
        if target is None:
            raise HTTPException(status_code=404, detail=f"Document '{safe_name}' not found.")

        if raw:
            return FileResponse(target, filename=safe_name)

        suffix = target.suffix.lower()
        doc_hash = compute_file_sha256(target)
        if suffix == ".pdf":
            pages = read_canonical_pdf_pages(target)
            if page is not None:
                if page < 1 or page > len(pages):
                    raise HTTPException(status_code=400, detail="Page out of bounds.")
                return {
                    "filename": safe_name,
                    "document_hash": doc_hash,
                    "page": page,
                    "page_count": len(pages),
                    "text": pages[page - 1],
                }
            return {"filename": safe_name, "document_hash": doc_hash, "page_count": len(pages), "pages": pages}
        if suffix == ".csv":
            headers, rows = read_canonical_csv_rows(target)
            # Deduplicate numeric index keys for clean display
            row_list = [v for k, v in rows.items() if k.isdigit()]
            return {"filename": safe_name, "document_hash": doc_hash, "headers": headers, "rows": row_list}
        return {
            "filename": safe_name,
            "document_hash": doc_hash,
            "text": target.read_text(encoding="utf-8", errors="replace"),
        }

    @app.post("/api/projects/{project_id}/reviews")
    def submit_review(project_id: str, review: HumanReviewUpdate) -> dict[str, Any]:
        saved = service.save_human_review(project_id, review)
        return saved.model_dump()

    @app.get("/api/projects/{project_id}/reviews")
    def list_reviews(project_id: str) -> dict[str, Any]:
        return {"reviews": [r.model_dump() for r in service.list_human_reviews(project_id)]}

    @app.post("/api/upload")
    async def upload_project(
        project_name: str = Form(...),
        budget_cap_cents: int = Form(40_000_000),
        daily_delay_cost_cents: int = Form(2_500_000),
        files: list[UploadFile] = File(...),
    ) -> dict[str, Any]:
        """Bring-Your-Own-Documents endpoint creating an isolated user project."""
        slug = re.sub(r"[^a-z0-9\-]+", "-", project_name.lower()).strip("-") or "uploaded"
        proj_id = f"byod-{slug[:24]}-{uuid.uuid4().hex[:6]}"
        proj_dir = cfg.projects_dir / proj_id
        docs_dir = proj_dir / "documents"
        docs_dir.mkdir(parents=True, exist_ok=True)

        allowed = {".pdf", ".csv", ".json", ".txt", ".md", ".docx"}
        saved_files: list[str] = []
        missing_warnings: list[str] = []

        for up in files:
            orig_name = Path(up.filename or "upload.txt").name
            ext = Path(orig_name).suffix.lower()
            if ext not in allowed:
                raise HTTPException(status_code=400, detail=f"Unsupported file type '{ext}' for '{orig_name}'.")
            content = await up.read()
            if len(content) > cfg.max_upload_bytes:
                raise HTTPException(status_code=413, detail=f"File '{orig_name}' exceeds maximum upload size.")
            dest = (docs_dir / orig_name).resolve()
            if not dest.is_relative_to(docs_dir.resolve()):
                raise HTTPException(status_code=400, detail="Invalid upload filename.")
            dest.write_bytes(content)
            saved_files.append(orig_name)

        meta = {
            "project_id": proj_id,
            "project_name": project_name,
            "synthetic": False,
            "budget_cap_cents": budget_cap_cents,
            "daily_delay_cost_cents": daily_delay_cost_cents,
            "available_crew_units": 10,
            "baseline_completion_day": 100,
        }
        (proj_dir / "project_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

        lower_names = {n.lower() for n in saved_files}
        for req_hint in ("purchase_orders.csv", "datasheets.pdf", "schedule.csv"):
            if req_hint not in lower_names:
                missing_warnings.append(f"Recommended file '{req_hint}' not uploaded; assessments may be unresolved.")

        job = service.analyze_change(proj_id)
        return {
            "project_id": proj_id,
            "saved_files": saved_files,
            "missing_warnings": missing_warnings,
            "job": job.model_dump(),
        }

    @app.get("/api/templates/{template_name}")
    def download_byod_template(template_name: str) -> PlainTextResponse:
        templates = {
            "purchase_orders.csv": (
                "po_id,po_number,supplier,equipment_id,equipment_category,quantity,"
                "unit_cost_cents,total_cost_cents,committed_delivery_day,status,amendment_allowed\n"
                "PO-101,PO-2026-101,Sample Vendor,EQ-001,switchgear,1,"
                "8500000,8500000,50,ISSUED,True\n"
            ),
            "schedule.csv": (
                "activity_id,name,activity_type,duration_days,predecessors,"
                "linked_po_id,linked_equipment_id,is_milestone\n"
                "ACT-1,Deliver Switchgear,DELIVERY,50,,PO-101,EQ-001,False\n"
                "ACT-2,Install & Commission,COMMISSIONING,30,ACT-1,PO-101,EQ-001,True\n"
            ),
            "recovery_catalog.csv": (
                "action_id,action_type,title,target_po_id,target_equipment_id,"
                "replacement_equipment_id,inventory_id,affected_activity_id,"
                "direct_cost_cents,disruption_cost_cents,lead_time_days,delivery_day_override,"
                "requires_engineering_approval,approval_granted,is_safety_critical_waiver,"
                "resolves_requirements,satisfies_quantity,mutually_exclusive_group,"
                "depends_on_action_ids,supplier_available,resource_units_required\n"
                "OPT-1,UPGRADE_EQUIPMENT,Upgrade Switchgear to 65 kA,PO-101,EQ-001,,,"
                "ACT-1,12000000,0,10,60,False,True,False,"
                "short_circuit_current_rating,1,G1,,True,2\n"
            ),
        }
        if template_name not in templates:
            raise HTTPException(status_code=404, detail="Template not found.")
        return PlainTextResponse(templates[template_name], media_type="text/csv")

    @app.get("/api/projects/{project_id}/certificate.json")
    def get_certificate_json(project_id: str) -> dict[str, Any]:
        try:
            bundle, _, _ = service.ingest_project(project_id)
            job = service.analyze_change(project_id)
            return build_decision_certificate_json(bundle, job)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/projects/{project_id}/certificate.pdf")
    def get_certificate_pdf(project_id: str) -> Response:
        try:
            bundle, _, _ = service.ingest_project(project_id)
            job = service.analyze_change(project_id)
            cert = build_decision_certificate_json(bundle, job)
            pdf_bytes = render_decision_certificate_pdf(cert)
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={"Content-Disposition": f'attachment; filename="{bundle.project_id}_decision_certificate.pdf"'},
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/benchmarks")
    def get_benchmarks() -> dict[str, Any]:
        res_path = cfg.root_dir / "results" / "RESULTS.json"
        if not res_path.is_file():
            return {
                "evaluated": False,
                "message": "Not evaluated — run scripts/run_evaluation.py to populate results/RESULTS.json.",
            }
        return {"evaluated": True, "results": json.loads(res_path.read_text(encoding="utf-8"))}

    @app.get("/api/mcp/tools")
    async def get_mcp_tools() -> dict[str, Any]:
        """Introspect live registered tools from the official Python MCPServer."""
        from specripple.mcp_server import mcp as mcp_srv

        tools = await mcp_srv.list_tools()
        return {
            "server_name": "specripple-procurement-intelligence",
            "simulated_amber_client": "scripts/amber_simulator.py (local stdio simulation only — not Kaya production)",
            "tool_count": len(tools),
            "tools": [{"name": t.name, "description": t.description or ""} for t in tools],
        }

    dist_dir = cfg.root_dir / "frontend" / "dist"
    if dist_dir.is_dir():
        app.mount("/", StaticFiles(directory=str(dist_dir), html=True), name="frontend")

    return app


app = create_app()
