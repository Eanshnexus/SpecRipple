"""Immutable content-addressed DocumentSnapshot store.

Independently verifies source bytes (SHA-256), extracts canonical page/row text
once per unique (path, sha256), and invalidates automatically if source bytes change.
"""

from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass
from pathlib import Path
from threading import RLock

import pymupdf
from docx import Document as DocxDocument


@dataclass(frozen=True)
class DocumentSnapshot:
    """Immutable canonical snapshot verified against exact source bytes."""

    resolved_path: Path
    filename: str
    bytes_sha256: str
    suffix: str
    pages: tuple[str, ...]
    csv_headers: tuple[str, ...]
    csv_rows: dict[str, dict[str, str]]
    raw_text: str


def _safe_resolve_source(base_dir: Path, filename: str, filepath_hint: str | None = None) -> Path | None:
    """Resolve source file strictly inside base_dir, blocking path traversal."""
    base_resolved = base_dir.resolve()
    candidates: list[Path] = []
    if filepath_hint:
        p = Path(filepath_hint)
        if not p.is_absolute():
            p = base_resolved / p
        candidates.append(p)
    candidates.append(base_resolved / filename)
    candidates.append(base_resolved / "documents" / filename)

    for cand in candidates:
        try:
            resolved = cand.resolve()
            if resolved.is_relative_to(base_resolved) and resolved.is_file():
                return resolved
        except Exception:
            continue
    return None


class SnapshotStore:
    """Thread-safe cache of immutable DocumentSnapshots keyed by (resolved_path, sha256)."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._cache: dict[tuple[str, str], DocumentSnapshot] = {}

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()

    def size(self) -> int:
        with self._lock:
            return len(self._cache)

    def get_or_build(
        self,
        base_dir: Path,
        filename: str,
        filepath_hint: str | None = None,
    ) -> tuple[DocumentSnapshot | None, bool]:
        """Return (snapshot, cache_hit) after verifying current bytes SHA-256 on disk."""
        resolved = _safe_resolve_source(base_dir, filename, filepath_hint)
        if resolved is None:
            return None, False

        raw_bytes = resolved.read_bytes()
        actual_hash = hashlib.sha256(raw_bytes).hexdigest()
        key = (str(resolved), actual_hash)

        with self._lock:
            cached = self._cache.get(key)
            if cached is not None:
                return cached, True

        suffix = resolved.suffix.lower()
        pages: tuple[str, ...] = ()
        csv_headers: tuple[str, ...] = ()
        csv_rows: dict[str, dict[str, str]] = {}
        raw_text = ""

        if suffix == ".pdf":
            extracted: list[str] = []
            with pymupdf.open(stream=raw_bytes, filetype="pdf") as doc:
                for page in doc:
                    extracted.append(page.get_text("text"))
            pages = tuple(extracted)
        elif suffix == ".csv":
            text_stream = io.StringIO(raw_bytes.decode("utf-8", errors="replace"))
            reader = csv.DictReader(text_stream)
            csv_headers = tuple(reader.fieldnames or [])
            id_cols = (
                "id",
                "row_id",
                "po_id",
                "equipment_id",
                "activity_id",
                "action_id",
                "inventory_id",
                "submittal_id",
            )
            for idx, row in enumerate(reader, start=1):
                clean_row = {str(k): str(v or "") for k, v in row.items()}
                csv_rows[str(idx)] = clean_row
                for id_col in id_cols:
                    if id_col in clean_row and clean_row[id_col]:
                        csv_rows[clean_row[id_col]] = clean_row
        elif suffix in {".txt", ".md", ".json"}:
            raw_text = raw_bytes.decode("utf-8", errors="replace")
            pages = (raw_text,)
        elif suffix == ".docx":
            doc = DocxDocument(io.BytesIO(raw_bytes))
            parts: list[str] = [p.text for p in doc.paragraphs if p.text.strip()]
            for tbl in doc.tables:
                for row in tbl.rows:
                    parts.append(" | ".join(cell.text.strip() for cell in row.cells))
            raw_text = "\n".join(parts)
            pages = (raw_text,)

        snap = DocumentSnapshot(
            resolved_path=resolved,
            filename=resolved.name,
            bytes_sha256=actual_hash,
            suffix=suffix,
            pages=pages,
            csv_headers=csv_headers,
            csv_rows=csv_rows,
            raw_text=raw_text,
        )

        with self._lock:
            # Evict any stale snapshots for the same path if bytes changed
            stale_keys = [k for k in self._cache if k[0] == str(resolved) and k[1] != actual_hash]
            for sk in stale_keys:
                del self._cache[sk]
            self._cache[key] = snap

        return snap, False


GLOBAL_SNAPSHOT_STORE = SnapshotStore()
