"""Independent source evidence verifier (`evidence_check.py`).

Never trusts the extractor's reported spans or claims blindly:
1. Safely resolves the source file inside the allowed project root (blocks path traversal).
2. Recomputes SHA-256 and checks document_hash match.
3. Re-opens the original PDF/CSV/DOCX/TXT document independently.
4. Verifies page or row existence.
5. Distinguishes exact verbatim matches from whitespace-normalized matches.
6. Performs mechanical value consistency checks and computes quote relevance.
"""

from __future__ import annotations

import csv
import hashlib
import math
import re
from pathlib import Path
from typing import Any, Literal

import pymupdf
from docx import Document as DocxDocument

from specripple.extraction.units import extract_numbers_from_text
from specripple.schemas.evidence import EvidenceItem, EvidenceValidationResult


def compute_file_sha256(path: Path) -> str:
    """Compute SHA-256 hex digest for a file."""
    hasher = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def normalize_whitespace(text: str) -> str:
    """Collapse arbitrary whitespace sequences into single spaces."""
    return re.sub(r"\s+", " ", text).strip()


def _safe_resolve_source(base_dir: Path, filename: str, filepath_hint: str | None = None) -> Path | None:
    """Resolve source file safely under base_dir, preventing path traversal."""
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


def read_canonical_pdf_pages(path: Path) -> list[str]:
    """Extract canonical page text representation from a PDF via PyMuPDF."""
    pages: list[str] = []
    with pymupdf.open(path) as doc:
        for page in doc:
            pages.append(page.get_text("text"))
    return pages


def read_canonical_csv_rows(path: Path) -> tuple[list[str], dict[str, dict[str, str]]]:
    """Read CSV rows keyed by 1-based row index and any explicit ID column."""
    rows_by_id: dict[str, dict[str, str]] = {}
    headers: list[str] = []
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        headers = list(reader.fieldnames or [])
        for idx, row in enumerate(reader, start=1):
            clean_row = {str(k): str(v or "") for k, v in row.items()}
            rows_by_id[str(idx)] = clean_row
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
            for id_col in id_cols:
                if id_col in clean_row and clean_row[id_col]:
                    rows_by_id[clean_row[id_col]] = clean_row
    return headers, rows_by_id


def read_canonical_docx_text(path: Path) -> str:
    """Extract canonical text from DOCX paragraphs and tables."""
    doc = DocxDocument(str(path))
    parts: list[str] = []
    for p in doc.paragraphs:
        if p.text.strip():
            parts.append(p.text)
    for tbl in doc.tables:
        for row in tbl.rows:
            parts.append(" | ".join(cell.text.strip() for cell in row.cells))
    return "\n".join(parts)


def compute_relevance_score(quote: str, claim_tokens: list[str]) -> float:
    """Estimate token-level relevance of the cited quote to the claimed finding/parameter."""
    if not quote.strip() or not claim_tokens:
        return 0.0
    quote_tokens = set(re.findall(r"[a-z0-9]{2,}", quote.lower()))
    target_tokens = {t.lower() for t in claim_tokens if len(t) >= 2}
    if not target_tokens:
        return 0.5
    overlap = len(quote_tokens & target_tokens)
    return round(min(1.0, overlap / max(1, min(len(target_tokens), 4))), 4)


def verify_evidence_item(
    item: EvidenceItem,
    evidence_index: int,
    project_dir: Path,
    filepath_map: dict[str, str] | None = None,
    expected_value: float | str | bool | None = None,
    claim_tokens: list[str] | None = None,
) -> EvidenceValidationResult:
    """Independently verify a single EvidenceItem against its source document on disk."""
    hint = (filepath_map or {}).get(item.document_id)
    source_path = _safe_resolve_source(project_dir, item.filename, hint)
    if source_path is None:
        return EvidenceValidationResult(
            evidence_index=evidence_index,
            document_id=item.document_id,
            filename=item.filename,
            file_exists=False,
            hash_matches=False,
            location_exists=False,
            verbatim_match=False,
            whitespace_normalized_match=False,
            value_consistent=None,
            relevance_score=0.0,
            status="missing_source",
            details=f"Source file '{item.filename}' not found inside project directory.",
        )

    actual_hash = compute_file_sha256(source_path)
    hash_ok = actual_hash.lower() == item.document_hash.lower()
    if not hash_ok:
        return EvidenceValidationResult(
            evidence_index=evidence_index,
            document_id=item.document_id,
            filename=item.filename,
            file_exists=True,
            hash_matches=False,
            location_exists=False,
            verbatim_match=False,
            whitespace_normalized_match=False,
            value_consistent=None,
            relevance_score=0.0,
            status="mismatch",
            details=f"SHA-256 hash mismatch: expected {item.document_hash[:12]}..., got {actual_hash[:12]}...",
        )

    suffix = source_path.suffix.lower()
    target_text = ""
    location_ok = False

    if suffix == ".pdf":
        pages = read_canonical_pdf_pages(source_path)
        page_num = item.page or 1
        if 1 <= page_num <= len(pages):
            location_ok = True
            target_text = pages[page_num - 1]
    elif suffix == ".csv":
        _, rows_by_id = read_canonical_csv_rows(source_path)
        row_key = str(item.row_id or "")
        if row_key in rows_by_id:
            location_ok = True
            row_dict = rows_by_id[row_key]
            if item.column and item.column in row_dict:
                target_text = f"{item.column}={row_dict[item.column]}"
            else:
                target_text = " | ".join(f"{k}={v}" for k, v in row_dict.items())
    elif suffix in {".txt", ".md", ".json"}:
        location_ok = True
        target_text = source_path.read_text(encoding="utf-8", errors="replace")
    elif suffix == ".docx":
        location_ok = True
        target_text = read_canonical_docx_text(source_path)
    else:
        return EvidenceValidationResult(
            evidence_index=evidence_index,
            document_id=item.document_id,
            filename=item.filename,
            file_exists=True,
            hash_matches=True,
            location_exists=False,
            verbatim_match=False,
            whitespace_normalized_match=False,
            value_consistent=None,
            relevance_score=0.0,
            status="invalid_location",
            details=f"Unsupported file extension '{suffix}' for independent evidence verification.",
        )

    if not location_ok:
        return EvidenceValidationResult(
            evidence_index=evidence_index,
            document_id=item.document_id,
            filename=item.filename,
            file_exists=True,
            hash_matches=True,
            location_exists=False,
            verbatim_match=False,
            whitespace_normalized_match=False,
            value_consistent=None,
            relevance_score=0.0,
            status="invalid_location",
            details=f"Claimed location (page={item.page}, row_id={item.row_id}) does not exist.",
        )

    quote = item.quote
    verbatim_ok = False
    if quote:
        has_span = (
            item.char_start is not None
            and item.char_end is not None
            and 0 <= item.char_start < item.char_end <= len(target_text)
        )
        if has_span and item.char_start is not None and item.char_end is not None:
            if target_text[item.char_start : item.char_end] == quote:
                verbatim_ok = True
        if not verbatim_ok and quote in target_text:
            verbatim_ok = True

    norm_quote = normalize_whitespace(quote)
    norm_target = normalize_whitespace(target_text)
    norm_ok = bool(norm_quote) and (norm_quote in norm_target)

    # Mechanical value consistency check
    value_consistent: bool | None = None
    if expected_value is not None and (verbatim_ok or norm_ok):
        if isinstance(expected_value, (int, float)) and not isinstance(expected_value, bool):
            if math.isfinite(expected_value):
                nums = extract_numbers_from_text(quote)
                # Accept exact or unit-scaled (x1000 / /1000) numerical presence
                value_consistent = any(
                    math.isclose(n, expected_value, rel_tol=1e-3, abs_tol=1e-4)
                    or math.isclose(n * 1000.0, expected_value, rel_tol=1e-3, abs_tol=1e-4)
                    or math.isclose(n / 1000.0, expected_value, rel_tol=1e-3, abs_tol=1e-4)
                    for n in nums
                )
        elif isinstance(expected_value, str):
            value_consistent = expected_value.lower() in quote.lower()

    relevance = compute_relevance_score(quote, claim_tokens or [])

    status: Literal[
        "verified_verbatim",
        "verified_normalized",
        "mismatch",
        "missing_source",
        "invalid_location",
        "value_inconsistent",
    ]
    if not verbatim_ok and not norm_ok:
        status = "mismatch"
        details = "Quote text not found at claimed source location."
    elif value_consistent is False:
        status = "value_inconsistent"
        details = f"Quote verified at location, but claimed value '{expected_value}' is inconsistent with quote."
    elif verbatim_ok:
        status = "verified_verbatim"
        details = "Exact verbatim quote and SHA-256 hash verified."
    else:
        status = "verified_normalized"
        details = "Whitespace-normalized quote and SHA-256 hash verified."

    return EvidenceValidationResult(
        evidence_index=evidence_index,
        document_id=item.document_id,
        filename=item.filename,
        file_exists=True,
        hash_matches=True,
        location_exists=True,
        verbatim_match=verbatim_ok,
        whitespace_normalized_match=norm_ok,
        value_consistent=value_consistent,
        relevance_score=relevance,
        status=status,
        details=details,
    )


def verify_finding_evidence(
    evidence_items: list[EvidenceItem],
    project_dir: Path,
    filepath_map: dict[str, str] | None = None,
    expected_values: list[Any] | None = None,
    claim_tokens: list[str] | None = None,
) -> tuple[str, list[EvidenceValidationResult]]:
    """Verify all EvidenceItems attached to a finding and summarize status."""
    if not evidence_items:
        return "failed", []

    results: list[EvidenceValidationResult] = []
    for idx, ev in enumerate(evidence_items):
        exp = expected_values[idx] if expected_values and idx < len(expected_values) else None
        res = verify_evidence_item(
            item=ev,
            evidence_index=idx,
            project_dir=project_dir,
            filepath_map=filepath_map,
            expected_value=exp,
            claim_tokens=claim_tokens,
        )
        results.append(res)

    statuses = {r.status for r in results}
    if all(s == "verified_verbatim" for s in statuses):
        return "verified_verbatim", results
    if all(s in {"verified_verbatim", "verified_normalized"} for s in statuses):
        return "verified_normalized", results
    if any(s in {"verified_verbatim", "verified_normalized"} for s in statuses):
        return "partial", results
    return "failed", results
