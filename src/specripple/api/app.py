"""FastAPI REST backend sharing identical SpecRippleService core logic with MCP."""

from __future__ import annotations

import asyncio
import json
import re
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Awaitable, Callable, TypeVar

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from specripple.config import Settings
from specripple.evidence_check import compute_file_sha256, read_canonical_csv_rows, read_canonical_pdf_pages
from specripple.pipeline import SpecRippleService
from specripple.reports.certificate import build_decision_certificate_json, render_decision_certificate_pdf
from specripple.schemas.jobs import HumanReviewUpdate
from specripple.schemas.recovery import CounterfactualRequest

T = TypeVar("T")


class _SlidingRateLimiter:
    """In-memory per-IP sliding window limiter safe for single-worker public demos."""

    def __init__(self, general_rpm: int, compute_rpm: int, max_ips: int = 2048) -> None:
        self.general_rpm = max(1, general_rpm)
        self.compute_rpm = max(1, compute_rpm)
        self.max_ips = max_ips
        self._general: dict[str, deque[float]] = defaultdict(deque)
        self._compute: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, client_ip: str, is_compute: bool) -> bool:
        now = time.monotonic()
        cutoff = now - 60.0
        bucket_map = self._compute if is_compute else self._general
        limit = self.compute_rpm if is_compute else self.general_rpm
        if len(bucket_map) > self.max_ips and client_ip not in bucket_map:
            bucket_map.clear()
        q = bucket_map[client_ip]
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True


def _extract_client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for", "")
    if xff:
        return xff.split(",")[0].strip() or "unknown"
    return request.client.host if request.client else "unknown"


def _is_compute_path(path: str, method: str) -> bool:
    if method == "POST" and any(
        path.endswith(suf) for suf in ("/analyze", "/delta", "/impact", "/recovery", "/simulate")
    ):
        return True
    if method == "GET" and (path.endswith("/certificate.pdf") or path.endswith("/certificate.json")):
        return True
    return False


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings.load()
    service = SpecRippleService(cfg)
    limiter = _SlidingRateLimiter(cfg.rate_limit_rpm, cfg.compute_rate_limit_rpm)
    compute_sem = asyncio.Semaphore(max(1, cfg.max_concurrent_computes))

    def _resolve_demo_project_id() -> str | None:
        if cfg.public_demo_project_id:
            return cfg.public_demo_project_id
        sample = next((p["project_id"] for p in service.list_available_projects() if p.get("split") == "samples"), None)
        return str(sample) if sample else None

    demo_project_id = _resolve_demo_project_id() if cfg.public_demo_mode else None

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if cfg.public_demo_mode and demo_project_id:
            # Pre-seed ephemeral SQLite with synthetic sample project so restarts stay ready immediately
            try:
                service.analyze_change(demo_project_id, force_rerun=False)
            except Exception:
                pass
        yield

    app = FastAPI(
        title="SpecRipple API",
        version="0.3.0",
        description="Evidence-Grounded Procurement Change Intelligence REST API",
        docs_url=None if cfg.public_demo_mode else "/docs",
        redoc_url=None if cfg.public_demo_mode else "/redoc",
        openapi_url=None if cfg.public_demo_mode else "/openapi.json",
        lifespan=lifespan,
    )

    if cfg.allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(cfg.allowed_origins),
            allow_credentials=False,
            allow_methods=["GET", "POST"] if cfg.public_demo_mode else ["*"],
            allow_headers=["Content-Type"] if cfg.public_demo_mode else ["*"],
        )

    def _ensure_allowed_project(project_id: str) -> None:
        if cfg.public_demo_mode and (demo_project_id is None or project_id != demo_project_id):
            raise HTTPException(
                status_code=403,
                detail="Public demonstration mode is restricted to the synthetic sample project.",
            )

    async def _run_bounded(fn: Callable[[], T]) -> T:
        if not cfg.public_demo_mode:
            return fn()
        try:
            await asyncio.wait_for(compute_sem.acquire(), timeout=2.0)
        except asyncio.TimeoutError as exc:
            raise HTTPException(
                status_code=503,
                detail="Server busy with concurrent analyses. Please retry shortly.",
            ) from exc
        try:
            return await asyncio.wait_for(asyncio.to_thread(fn), timeout=cfg.compute_timeout_sec)
        except asyncio.TimeoutError as exc:
            raise HTTPException(
                status_code=504,
                detail="Computation timed out under public demonstration limits.",
            ) from exc
        finally:
            compute_sem.release()

    if cfg.public_demo_mode:

        @app.middleware("http")
        async def public_demo_guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
            path = request.url.path
            if path.startswith("/api/") and path != "/api/health":
                cl_hdr = request.headers.get("content-length")
                if cl_hdr is not None:
                    try:
                        if int(cl_hdr) > cfg.max_json_body_bytes:
                            return JSONResponse(
                                status_code=413,
                                content={"detail": "Request payload exceeds public demonstration size limit."},
                            )
                    except ValueError:
                        return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header."})
                if request.method in ("POST", "PUT", "PATCH"):
                    raw_body = await request.body()
                    if len(raw_body) > cfg.max_json_body_bytes:
                        return JSONResponse(
                            status_code=413,
                            content={"detail": "Request payload exceeds public demonstration size limit."},
                        )

                client_ip = _extract_client_ip(request)
                is_comp = _is_compute_path(path, request.method)
                if not limiter.allow(client_ip, is_compute=is_comp):
                    return JSONResponse(
                        status_code=429,
                        headers={"Retry-After": "60"},
                        content={"detail": "Rate limit exceeded in public demonstration mode. Please wait a moment."},
                    )

            response: Response = await call_next(request)
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
            if path.startswith("/api/"):
                response.headers["Cache-Control"] = "no-store"
            return response

        @app.exception_handler(Exception)
        async def safe_public_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
            return JSONResponse(status_code=500, content={"detail": "Internal server error."})

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "offline_mode": not cfg.enable_llm,
            "public_demo_mode": cfg.public_demo_mode,
            "uploads_enabled": not cfg.public_demo_mode,
            "mcp_server": "specripple-procurement-intelligence",
            "version": "0.3.0",
        }

    @app.get("/api/projects")
    def list_projects() -> dict[str, Any]:
        projects = service.list_available_projects()
        if cfg.public_demo_mode:
            projects = [p for p in projects if demo_project_id and p["project_id"] == demo_project_id]
        return {"projects": projects}

    @app.get("/api/projects/{project_id}")
    async def get_project(project_id: str) -> dict[str, Any]:
        _ensure_allowed_project(project_id)
        try:
            bundle, _, pdir = await _run_bounded(lambda: service.ingest_project(project_id))
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Project not found.") from exc
        jobs = service.job_store.list_jobs(bundle.project_id, limit=10)
        reviews = [] if cfg.public_demo_mode else service.list_human_reviews(bundle.project_id)
        return {
            "bundle": bundle.model_dump(),
            "project_dir": bundle.project_id if cfg.public_demo_mode else str(pdir),
            "jobs": [j.model_dump() for j in jobs],
            "human_reviews": [r.model_dump() for r in reviews],
        }

    @app.post("/api/projects/{project_id}/analyze")
    async def analyze_project(project_id: str, force_rerun: bool = False) -> dict[str, Any]:
        _ensure_allowed_project(project_id)
        eff_force = False if cfg.public_demo_mode else force_rerun
        try:
            job = await _run_bounded(lambda: service.analyze_change(project_id, force_rerun=eff_force))
            return job.model_dump()
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Project not found.") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/projects/{project_id}/delta")
    async def run_delta(project_id: str) -> dict[str, Any]:
        _ensure_allowed_project(project_id)
        try:
            out = await _run_bounded(lambda: service.diff_specification(project_id))
            return out.model_dump()
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Project not found.") from exc

    @app.post("/api/projects/{project_id}/impact")
    async def run_impact(project_id: str) -> dict[str, Any]:
        _ensure_allowed_project(project_id)
        try:
            out = await _run_bounded(lambda: service.assess_impact(project_id))
            return out.model_dump()
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Project not found.") from exc

    @app.post("/api/projects/{project_id}/recovery")
    async def run_recovery(project_id: str) -> dict[str, Any]:
        _ensure_allowed_project(project_id)
        try:
            out = await _run_bounded(lambda: service.plan_recovery(project_id))
            return out.model_dump()
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Project not found.") from exc

    @app.post("/api/projects/{project_id}/simulate")
    async def simulate_recovery(project_id: str, req: CounterfactualRequest) -> dict[str, Any]:
        _ensure_allowed_project(project_id)
        try:
            eff_req = req.model_copy(update={"project_id": project_id})
            out = await _run_bounded(lambda: service.plan_recovery(project_id, counterfactual=eff_req))
            return out.model_dump()
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Project not found.") from exc

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str) -> dict[str, Any]:
        job = service.get_job(job_id)
        if job is None or (cfg.public_demo_mode and (demo_project_id is None or job.project_id != demo_project_id)):
            raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
        return job.model_dump()

    @app.get("/api/projects/{project_id}/documents/{filename}")
    def get_document_content(project_id: str, filename: str, page: int | None = None, raw: bool = False) -> Any:
        _ensure_allowed_project(project_id)
        if cfg.public_demo_mode and raw:
            raise HTTPException(status_code=403, detail="Raw file downloads are disabled in public demonstration mode.")
        try:
            _, _, pdir = service.ingest_project(project_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Project not found.") from exc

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
            row_list = [v for k, v in rows.items() if k.isdigit()]
            return {"filename": safe_name, "document_hash": doc_hash, "headers": headers, "rows": row_list}
        return {
            "filename": safe_name,
            "document_hash": doc_hash,
            "text": target.read_text(encoding="utf-8", errors="replace"),
        }

    @app.post("/api/projects/{project_id}/reviews")
    def submit_review(project_id: str, review: HumanReviewUpdate) -> dict[str, Any]:
        _ensure_allowed_project(project_id)
        if cfg.public_demo_mode:
            # Ephemeral stateless response only; do not mutate shared SQLite across public visitors
            return review.model_copy(
                update={
                    "item_id": review.item_id[:64],
                    "reviewer_name": review.reviewer_name[:80],
                    "notes": review.notes[:240],
                    "updated_at": "session-ephemeral",
                }
            ).model_dump()
        saved = service.save_human_review(project_id, review)
        return saved.model_dump()

    @app.get("/api/projects/{project_id}/reviews")
    def list_reviews(project_id: str) -> dict[str, Any]:
        _ensure_allowed_project(project_id)
        if cfg.public_demo_mode:
            return {"reviews": []}
        return {"reviews": [r.model_dump() for r in service.list_human_reviews(project_id)]}

    @app.post("/api/upload")
    async def upload_project(
        project_name: str = Form(...),
        budget_cap_cents: int = Form(40_000_000),
        daily_delay_cost_cents: int = Form(2_500_000),
        files: list[UploadFile] = File(...),
    ) -> dict[str, Any]:
        """Bring-Your-Own-Documents endpoint creating an isolated user project."""
        if cfg.public_demo_mode:
            raise HTTPException(
                status_code=403,
                detail="Document upload is disabled in restricted public demonstration mode.",
            )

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
    async def get_certificate_json(project_id: str) -> dict[str, Any]:
        _ensure_allowed_project(project_id)
        try:
            def _build() -> dict[str, Any]:
                bundle, _, _ = service.ingest_project(project_id)
                job = service.analyze_change(project_id)
                return build_decision_certificate_json(bundle, job)

            cert: dict[str, Any] = await _run_bounded(_build)
            return cert
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Project not found.") from exc

    @app.get("/api/projects/{project_id}/certificate.pdf")
    async def get_certificate_pdf(project_id: str) -> Response:
        _ensure_allowed_project(project_id)
        try:
            def _build_pdf() -> tuple[str, bytes]:
                bundle, _, _ = service.ingest_project(project_id)
                job = service.analyze_change(project_id)
                cert = build_decision_certificate_json(bundle, job)
                return bundle.project_id, render_decision_certificate_pdf(cert)

            pid, pdf_bytes = await _run_bounded(_build_pdf)
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={"Content-Disposition": f'attachment; filename="{pid}_decision_certificate.pdf"'},
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail="Project not found.") from exc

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
        if cfg.public_demo_mode:
            raise HTTPException(
                status_code=403,
                detail="MCP runtime introspection is disabled in restricted public demonstration mode.",
            )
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
