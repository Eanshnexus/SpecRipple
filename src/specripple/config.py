"""Runtime configuration for SpecRipple."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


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

    @classmethod
    def load(cls, root_dir: Path | None = None) -> "Settings":
        base = root_dir or Path(__file__).resolve().parents[2]
        db_rel = os.getenv("SPECRIPPLE_DB_PATH", "data/specripple.db")
        db_path = Path(db_rel) if Path(db_rel).is_absolute() else base / db_rel
        projects_dir = base / "data" / "projects"
        max_mb = int(os.getenv("SPECRIPPLE_MAX_UPLOAD_MB", "25"))
        enable_llm = os.getenv("SPECRIPPLE_ENABLE_LLM", "false").lower() == "true"
        return cls(
            root_dir=base,
            db_path=db_path,
            projects_dir=projects_dir,
            host=os.getenv("SPECRIPPLE_HOST", "127.0.0.1"),
            port=int(os.getenv("SPECRIPPLE_PORT", "8000")),
            max_upload_bytes=max_mb * 1024 * 1024,
            enable_llm=enable_llm,
            gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
            llm_model=os.getenv("SPECRIPPLE_LLM_MODEL", "gemini-2.5-flash"),
        )
