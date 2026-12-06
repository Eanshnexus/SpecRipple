"""Shared pure-Python pipeline service used identically by REST API, MCP server, and evaluation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from specripple.agents.delta import run_delta_intelligence
from specripple.agents.impact import run_impact_intelligence
from specripple.agents.recovery import run_recovery_intelligence
from specripple.confidence.calibrator import ConfidenceCalibrator
from specripple.config import Settings
from specripple.ingestion.loader import ingest_project_directory
from specripple.jobs.store import JobStore, compute_idempotency_key
from specripple.schemas.impact import ImpactIntelligenceOutput
from specripple.schemas.jobs import HumanReviewUpdate, JobRecord
from specripple.schemas.procurement import ProjectBundle
from specripple.schemas.recovery import CounterfactualRequest, RecoveryIntelligenceOutput
from specripple.schemas.requirements import DeltaIntelligenceOutput


class SpecRippleService:
    """Unified SpecRipple service orchestrating ingestion, specialists, jobs, and reviews."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings.load()
        self.job_store = JobStore(self.settings.db_path)
        self._calibrator: ConfidenceCalibrator | None = None
        cal_path = self.settings.root_dir / "models" / "confidence_calibrator.json"
        if cal_path.is_file():
            self._calibrator = ConfidenceCalibrator.load(cal_path)

    def resolve_project_dir(self, project_id_or_path: str) -> Path:
        """Resolve a project ID or safe workspace-relative path to its directory."""
        cand = Path(project_id_or_path)
        if cand.is_dir():
            return cand.resolve()

        # Check uploaded projects dir and datasets splits
        search_roots = [
            self.settings.projects_dir / project_id_or_path,
            self.settings.root_dir / "datasets" / "samples" / project_id_or_path,
            self.settings.root_dir / "datasets" / "dev" / project_id_or_path,
            self.settings.root_dir / "datasets" / "val" / project_id_or_path,
            self.settings.root_dir / "datasets" / "test_a" / project_id_or_path,
            self.settings.root_dir / "datasets" / "test_b" / project_id_or_path,
            self.settings.root_dir / "datasets" / "scale" / project_id_or_path,
        ]
        for p in search_roots:
            if p.is_dir():
                return p.resolve()
        raise FileNotFoundError(f"Project '{project_id_or_path}' not found.")

    def list_available_projects(self) -> list[dict[str, Any]]:
        """List discoverable projects across uploaded projects and sample/benchmark splits."""
        found: list[dict[str, Any]] = []
        seen: set[str] = set()
        roots = [
            ("uploaded", self.settings.projects_dir),
            ("samples", self.settings.root_dir / "datasets" / "samples"),
            ("scale", self.settings.root_dir / "datasets" / "scale"),
            ("dev", self.settings.root_dir / "datasets" / "dev"),
            ("val", self.settings.root_dir / "datasets" / "val"),
            ("test_a", self.settings.root_dir / "datasets" / "test_a"),
            ("test_b", self.settings.root_dir / "datasets" / "test_b"),
        ]
        for split_name, root in roots:
            if not root.is_dir():
                continue
            for child in sorted(root.iterdir()):
                if child.is_dir() and child.name not in seen:
                    seen.add(child.name)
                    meta_path = child / "project_meta.json"
                    name = child.name
                    synthetic = split_name != "uploaded"
                    if meta_path.is_file():
                        import json

                        meta = json.loads(meta_path.read_text(encoding="utf-8"))
                        name = meta.get("project_name", name)
                        synthetic = bool(meta.get("synthetic", synthetic))
                    found.append(
                        {
                            "project_id": child.name,
                            "project_name": name,
                            "split": split_name,
                            "synthetic": synthetic,
                            "path": str(child),
                        }
                    )
        return found

    def ingest_project(self, project_id_or_path: str) -> tuple[ProjectBundle, dict[str, str], Path]:
        pdir = self.resolve_project_dir(project_id_or_path)
        bundle, fmap = ingest_project_directory(pdir, max_upload_bytes=self.settings.max_upload_bytes)
        return bundle, fmap, pdir

    def diff_specification(self, project_id_or_path: str) -> DeltaIntelligenceOutput:
        bundle, _, pdir = self.ingest_project(project_id_or_path)
        return run_delta_intelligence(bundle, pdir)

    def assess_impact(
        self,
        project_id_or_path: str,
        delta_output: DeltaIntelligenceOutput | None = None,
    ) -> ImpactIntelligenceOutput:
        bundle, fmap, pdir = self.ingest_project(project_id_or_path)
        delta = delta_output or run_delta_intelligence(bundle, pdir)
        return run_impact_intelligence(bundle, delta, pdir, fmap, calibrator=self._calibrator)

    def plan_recovery(
        self,
        project_id_or_path: str,
        impact_output: ImpactIntelligenceOutput | None = None,
        counterfactual: CounterfactualRequest | None = None,
    ) -> RecoveryIntelligenceOutput:
        bundle, fmap, pdir = self.ingest_project(project_id_or_path)
        if impact_output is None:
            delta = run_delta_intelligence(bundle, pdir)
            impact_output = run_impact_intelligence(bundle, delta, pdir, fmap, calibrator=self._calibrator)
        return run_recovery_intelligence(bundle, impact_output, counterfactual=counterfactual)

    def analyze_change(
        self,
        project_id_or_path: str,
        config_tag: str = "default",
        force_rerun: bool = False,
    ) -> JobRecord:
        """Run full idempotent, checkpointed ECMR assessment job persisted in SQLite."""
        bundle, fmap, pdir = self.ingest_project(project_id_or_path)
        idem_key = compute_idempotency_key(
            bundle.project_id,
            [d.document_hash for d in bundle.documents],
            config_tag=f"{config_tag}@v2.1",
        )
        if force_rerun:
            idem_key = f"{idem_key}-{len(self.job_store.list_jobs(bundle.project_id)) + 1}"

        job, existed = self.job_store.create_or_get_job(bundle.project_id, idem_key)
        if existed and job.status == "COMPLETED" and job.recovery_result and "readiness_status" in job.recovery_result:
            return job

        return self.resume_job(job.job_id, bundle=bundle, fmap=fmap, pdir=pdir)

    def resume_job(
        self,
        job_id: str,
        bundle: ProjectBundle | None = None,
        fmap: dict[str, str] | None = None,
        pdir: Path | None = None,
    ) -> JobRecord:
        """Resume a job from its last verified SQLite checkpoint without duplicating completed stages."""
        job = self.job_store.get_job(job_id)
        if job is None:
            raise KeyError(f"Job '{job_id}' not found.")
        if job.status == "COMPLETED":
            return job

        stage_map = {s.stage: s.status for s in job.stages}

        try:
            if bundle is None or fmap is None or pdir is None:
                self.job_store.update_stage(job_id, "ingest", "RUNNING", "Ingesting documents...")
                bundle, fmap, pdir = self.ingest_project(job.project_id)
            self.job_store.update_stage(job_id, "ingest", "COMPLETED", f"Ingested {len(bundle.documents)} documents.")

            # Stage 2: Delta
            if stage_map.get("delta") == "COMPLETED" and job.delta_result is not None:
                delta_out = DeltaIntelligenceOutput.model_validate(job.delta_result)
            else:
                self.job_store.update_stage(job_id, "delta", "RUNNING", "Running Delta Intelligence...")
                delta_out = run_delta_intelligence(bundle, pdir)
                self.job_store.update_stage(
                    job_id,
                    "delta",
                    "COMPLETED",
                    f"Extracted {len(delta_out.changes)} requirement comparisons.",
                    delta_result=delta_out.model_dump(),
                )

            # Stage 3: Impact
            if stage_map.get("impact") == "COMPLETED" and job.impact_result is not None:
                impact_out = ImpactIntelligenceOutput.model_validate(job.impact_result)
            else:
                self.job_store.update_stage(job_id, "impact", "RUNNING", "Running Impact Intelligence...")
                impact_out = run_impact_intelligence(bundle, delta_out, pdir, fmap, calibrator=self._calibrator)
                self.job_store.update_stage(
                    job_id,
                    "impact",
                    "COMPLETED",
                    f"Evaluated {len(impact_out.evaluations)} commitment links.",
                    impact_result=impact_out.model_dump(),
                )

            # Stage 4: Recovery
            if stage_map.get("recovery") == "COMPLETED" and job.recovery_result is not None:
                rec_out = RecoveryIntelligenceOutput.model_validate(job.recovery_result)
            else:
                self.job_store.update_stage(job_id, "recovery", "RUNNING", "Running Recovery Intelligence...")
                rec_out = run_recovery_intelligence(bundle, impact_out)
                self.job_store.update_stage(
                    job_id,
                    "recovery",
                    "COMPLETED",
                    f"Solver status: {rec_out.status} ({len(rec_out.pareto_frontier)} Pareto plans).",
                    recovery_result=rec_out.model_dump(),
                )

            return self.job_store.update_stage(
                job_id,
                "complete",
                "COMPLETED",
                "Assessment completed.",
                job_status="COMPLETED",
            )
        except Exception as exc:
            return self.job_store.update_stage(
                job_id,
                job.current_stage,
                "FAILED",
                message=str(exc),
                job_status="FAILED",
                error_reason=str(exc),
            )

    def get_job(self, job_id: str) -> JobRecord | None:
        return self.job_store.get_job(job_id)

    def save_human_review(self, project_id: str, review: HumanReviewUpdate) -> HumanReviewUpdate:
        return self.job_store.save_human_review(project_id, review)

    def list_human_reviews(self, project_id: str) -> list[HumanReviewUpdate]:
        return self.job_store.list_human_reviews(project_id)
