"""SQLite persistence for resumable jobs, idempotency, and human review decisions."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from specripple.schemas.jobs import HumanReviewUpdate, JobRecord, JobStageProgress


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def compute_idempotency_key(project_id: str, doc_hashes: list[str], config_tag: str = "default") -> str:
    """Compute stable idempotency key from project ID, document hashes, and config."""
    joined = f"{project_id}|{config_tag}|" + ",".join(sorted(doc_hashes))
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


class JobStore:
    """SQLite-backed store for jobs, checkpoints, and human review approvals."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    status TEXT NOT NULL,
                    current_stage TEXT NOT NULL,
                    stages_json TEXT NOT NULL,
                    error_reason TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    delta_json TEXT,
                    impact_json TEXT,
                    recovery_json TEXT,
                    metadata_json TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_idem ON jobs (idempotency_key)")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS human_reviews (
                    project_id TEXT NOT NULL,
                    item_id TEXT NOT NULL,
                    item_type TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    reviewer_name TEXT NOT NULL,
                    notes TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (project_id, item_id)
                )
                """
            )
            conn.commit()

    def create_or_get_job(self, project_id: str, idempotency_key: str) -> tuple[JobRecord, bool]:
        """Return existing completed/running job for idempotency_key, or create a new job."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM jobs WHERE idempotency_key = ? ORDER BY created_at DESC LIMIT 1",
                (idempotency_key,),
            ).fetchone()
            if row is not None and row["status"] in {"COMPLETED", "RUNNING", "QUEUED"}:
                return self._row_to_job(row), True

            job_id = f"job-{uuid.uuid4().hex[:12]}"
            now = _now_iso()
            stages = [
                JobStageProgress(stage=s, status="PENDING")  # type: ignore[arg-type]
                for s in ("ingest", "delta", "impact", "recovery", "complete")
            ]
            job = JobRecord(
                job_id=job_id,
                project_id=project_id,
                idempotency_key=idempotency_key,
                status="QUEUED",
                current_stage="ingest",
                stages=stages,
                created_at=now,
                updated_at=now,
            )
            conn.execute(
                """
                INSERT INTO jobs (
                    job_id, project_id, idempotency_key, status, current_stage,
                    stages_json, error_reason, created_at, updated_at,
                    delta_json, impact_json, recovery_json, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job.job_id,
                    job.project_id,
                    job.idempotency_key,
                    job.status,
                    job.current_stage,
                    json.dumps([s.model_dump() for s in job.stages]),
                    None,
                    job.created_at,
                    job.updated_at,
                    None,
                    None,
                    None,
                    json.dumps(job.execution_metadata),
                ),
            )
            conn.commit()
            return job, False

    def get_job(self, job_id: str) -> JobRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            if row is None:
                return None
            return self._row_to_job(row)

    def list_jobs(self, project_id: str | None = None, limit: int = 25) -> list[JobRecord]:
        with self._connect() as conn:
            if project_id:
                rows = conn.execute(
                    "SELECT * FROM jobs WHERE project_id = ? ORDER BY created_at DESC LIMIT ?",
                    (project_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [self._row_to_job(r) for r in rows]

    def update_stage(
        self,
        job_id: str,
        stage: str,
        stage_status: str,
        message: str = "",
        delta_result: dict[str, Any] | None = None,
        impact_result: dict[str, Any] | None = None,
        recovery_result: dict[str, Any] | None = None,
        job_status: str | None = None,
        error_reason: str | None = None,
    ) -> JobRecord:
        job = self.get_job(job_id)
        if job is None:
            raise KeyError(f"Job not found: {job_id}")

        now = _now_iso()
        for s in job.stages:
            if s.stage == stage:
                if stage_status == "RUNNING" and not s.started_at:
                    s.started_at = now
                if stage_status in {"COMPLETED", "FAILED"}:
                    s.completed_at = now
                s.status = stage_status  # type: ignore[assignment]
                s.message = message

        if delta_result is not None:
            job.delta_result = delta_result
        if impact_result is not None:
            job.impact_result = impact_result
        if recovery_result is not None:
            job.recovery_result = recovery_result

        new_status = job_status or ("FAILED" if stage_status == "FAILED" else "RUNNING")
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE jobs SET
                    status = ?,
                    current_stage = ?,
                    stages_json = ?,
                    error_reason = ?,
                    updated_at = ?,
                    delta_json = ?,
                    impact_json = ?,
                    recovery_json = ?
                WHERE job_id = ?
                """,
                (
                    new_status,
                    stage,
                    json.dumps([s.model_dump() for s in job.stages]),
                    error_reason,
                    now,
                    json.dumps(job.delta_result) if job.delta_result is not None else None,
                    json.dumps(job.impact_result) if job.impact_result is not None else None,
                    json.dumps(job.recovery_result) if job.recovery_result is not None else None,
                    job_id,
                ),
            )
            conn.commit()
        updated = self.get_job(job_id)
        assert updated is not None
        return updated

    def save_human_review(self, project_id: str, review: HumanReviewUpdate) -> HumanReviewUpdate:
        now = _now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO human_reviews (project_id, item_id, item_type, decision, reviewer_name, notes, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id, item_id) DO UPDATE SET
                    item_type=excluded.item_type,
                    decision=excluded.decision,
                    reviewer_name=excluded.reviewer_name,
                    notes=excluded.notes,
                    updated_at=excluded.updated_at
                """,
                (
                    project_id,
                    review.item_id,
                    review.item_type,
                    review.decision,
                    review.reviewer_name,
                    review.notes,
                    now,
                ),
            )
            conn.commit()
        return review.model_copy(update={"updated_at": now})

    def list_human_reviews(self, project_id: str) -> list[HumanReviewUpdate]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM human_reviews WHERE project_id = ? ORDER BY updated_at DESC",
                (project_id,),
            ).fetchall()
            return [
                HumanReviewUpdate(
                    item_id=r["item_id"],
                    item_type=r["item_type"],
                    decision=r["decision"],
                    reviewer_name=r["reviewer_name"],
                    notes=r["notes"],
                    updated_at=r["updated_at"],
                )
                for r in rows
            ]

    @staticmethod
    def _row_to_job(row: sqlite3.Row) -> JobRecord:
        stages = [JobStageProgress.model_validate(s) for s in json.loads(row["stages_json"])]
        return JobRecord(
            job_id=row["job_id"],
            project_id=row["project_id"],
            idempotency_key=row["idempotency_key"],
            status=row["status"],
            current_stage=row["current_stage"],
            stages=stages,
            error_reason=row["error_reason"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            delta_result=json.loads(row["delta_json"]) if row["delta_json"] else None,
            impact_result=json.loads(row["impact_json"]) if row["impact_json"] else None,
            recovery_result=json.loads(row["recovery_json"]) if row["recovery_json"] else None,
            execution_metadata=json.loads(row["metadata_json"]),
        )
