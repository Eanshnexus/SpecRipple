"""Runtime configuration for SpecRipple."""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path


def _parse_origins(raw: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in raw.split(",") if item.strip())


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    root_dir: Path
    db_path: Path
    projects_dir: Path
    host: str
    port: int
    max_upload_bytes: int
    enable_llm: bool
    gemini_api_key: str
    llm_model: str
    public_demo_mode: bool = False
    public_demo_project_id: str = ""
    allowed_origins: tuple[str, ...] = ("*",)
    max_json_body_bytes: int = 256 * 1024
    rate_limit_rpm: int = 60
    compute_rate_limit_rpm: int = 15
    max_concurrent_computes: int = 2
    compute_timeout_sec: float = 15.0

    @classmethod
    def load(cls, root_dir: Path | None = None) -> "Settings":
        if root_dir is not None:
            base = root_dir
        elif os.getenv("SPECRIPPLE_ROOT_DIR"):
            base = Path(os.environ["SPECRIPPLE_ROOT_DIR"]).resolve()
        else:
            source_candidate = Path(__file__).resolve().parents[2]
            if (source_candidate / "datasets").is_dir() or (source_candidate / "frontend").is_dir():
                base = source_candidate
            else:
                base = Path.cwd().resolve()
        public_demo_mode = os.getenv("SPECRIPPLE_PUBLIC_DEMO_MODE", "false").lower() == "true"

        default_db = (
            str(Path(tempfile.gettempdir()) / "specripple_demo.db")
            if public_demo_mode
            else "data/specripple.db"
        )
        db_rel = os.getenv("SPECRIPPLE_DB_PATH", default_db)
        db_path = Path(db_rel) if Path(db_rel).is_absolute() else base / db_rel
        projects_dir = base / "data" / "projects"

        max_mb = int(os.getenv("SPECRIPPLE_MAX_UPLOAD_MB", "25"))
        # Hard-disable external LLM calls and strip credentials in restricted public demo mode
        enable_llm = False if public_demo_mode else os.getenv("SPECRIPPLE_ENABLE_LLM", "false").lower() == "true"
        gemini_key = "" if public_demo_mode else os.getenv("GEMINI_API_KEY", "")

        origins_env = os.getenv("SPECRIPPLE_ALLOWED_ORIGINS", "")
        if public_demo_mode:
            allowed_origins = _parse_origins(origins_env)
        else:
            allowed_origins = _parse_origins(origins_env) or ("*",)

        default_host = "0.0.0.0" if public_demo_mode else os.getenv("SPECRIPPLE_HOST", "127.0.0.1")
        default_port = os.getenv("PORT", os.getenv("SPECRIPPLE_PORT", "8000"))

        return cls(
            root_dir=base,
            db_path=db_path,
            projects_dir=projects_dir,
            host=os.getenv("SPECRIPPLE_HOST", default_host),
            port=int(default_port),
            max_upload_bytes=max_mb * 1024 * 1024,
            enable_llm=enable_llm,
            gemini_api_key=gemini_key,
            llm_model=os.getenv("SPECRIPPLE_LLM_MODEL", "gemini-2.5-flash"),
            public_demo_mode=public_demo_mode,
            public_demo_project_id=os.getenv("SPECRIPPLE_PUBLIC_DEMO_PROJECT_ID", ""),
            allowed_origins=allowed_origins,
            max_json_body_bytes=int(os.getenv("SPECRIPPLE_MAX_JSON_BYTES", str(256 * 1024))),
            rate_limit_rpm=int(os.getenv("SPECRIPPLE_RATE_LIMIT_RPM", "60")),
            compute_rate_limit_rpm=int(os.getenv("SPECRIPPLE_COMPUTE_RATE_LIMIT_RPM", "15")),
            max_concurrent_computes=int(os.getenv("SPECRIPPLE_MAX_CONCURRENT_COMPUTES", "2")),
            compute_timeout_sec=float(os.getenv("SPECRIPPLE_COMPUTE_TIMEOUT_SEC", "15.0")),
        )
