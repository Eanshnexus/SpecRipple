"""General-purpose specification and datasheet extractor (PDF, DOCX, TXT).

Uses:
1. Canonical page/text extraction (PyMuPDF for PDF, python-docx for DOCX).
2. Clause segmentation preserving exact char_start / char_end / page / SHA-256 spans.
3. Semantic + lexical parameter identification (TF-IDF character n-grams + domain descriptors)
   while strictly preserving physical rating semantics (AIC != Withstand != SCCR).
4. Pint unit normalization.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pymupdf
from docx import Document as DocxDocument
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from specripple.evidence_check import compute_file_sha256
from specripple.extraction.units import normalize_quantity
from specripple.ingestion.snapshot import GLOBAL_SNAPSHOT_STORE
from specripple.schemas.evidence import EvidenceItem
from specripple.schemas.procurement import EquipmentAttribute
from specripple.schemas.requirements import TechnicalRequirement

# Canonical parameter descriptors for semantic parameter matching
PARAMETER_DESCRIPTORS: dict[str, tuple[str, str, list[str]]] = {
    "short_circuit_current_rating": (
        "assembly_sccr",
        "short-circuit current rating sccr assembly fault current rating ul 1558",
        ["short-circuit current rating", "sccr", "assembly fault rating"],
    ),
    "interrupting_rating": (
        "device_interrupting_capacity",
        "breaker interrupting rating aic kaic overcurrent protective device clear fault",
        ["interrupting rating", "aic", "kaic", "breaker interrupting"],
    ),
    "short_time_withstand_rating": (
        "bus_short_time_withstand_30cycle",
        "short-time withstand rating busbar withstand 30 cycles ansi bus bracing",
        ["withstand rating", "short-time withstand", "bus withstand"],
    ),
    "nominal_voltage": (
        "nominal_system_voltage",
        "nominal system voltage line-to-line operating voltage volts kilovolts",
        ["nominal system voltage", "nominal voltage", "operating voltage"],
    ),
    "continuous_current": (
        "continuous_bus_ampacity",
        "continuous bus current rating busbar ampacity continuous ampere rating",
        ["continuous bus current", "continuous current", "bus ampacity"],
    ),
    "transformer_capacity": (
        "transformer_kva_rating",
        "transformer continuous kva mva rating power capacity",
        ["transformer continuous kva", "transformer capacity", "kva rating"],
    ),
    "power_quality_metering": (
        "obligation_flag",
        "power quality metering modbus tcp telemetry monitoring integrated meter",
        ["power quality", "metering", "modbus tcp"],
    ),
    "enclosure_nema_type": (
        "categorical_enclosure",
        "enclosure nema protection class cabinet indoor outdoor weatherproof",
        ["enclosure nema", "nema protection", "nema type"],
    ),
    "ups_capacity": (
        "ups_continuous_kw",
        "ups continuous output capacity uninterruptible power supply kw mw",
        ["ups continuous output", "ups capacity", "uninterruptible power"],
    ),
    "battery_runtime": (
        "ups_battery_runtime",
        "full-load battery autonomy backup runtime minutes hours",
        ["battery autonomy", "battery runtime", "backup time"],
    ),
    "generator_prime_power": (
        "generator_kw_rating",
        "standby generator electrical prime power rating kw mw",
        ["generator electrical rating", "standby generator", "prime power"],
    ),
    "fuel_autonomy": (
        "generator_fuel_hours",
        "on-site fuel tank autonomy diesel storage hours",
        ["fuel tank autonomy", "fuel autonomy", "fuel storage"],
    ),
    "cooling_capacity": (
        "chiller_cooling_capacity",
        "net sensible cooling capacity chiller crah tons refrigeration kwth",
        ["cooling capacity", "sensible cooling", "chiller capacity"],
    ),
    "ambient_temperature": (
        "operating_ambient_temp",
        "maximum operating ambient temperature degc degf celsius fahrenheit",
        ["operating ambient temperature", "ambient temperature"],
    ),
    "thd_input": (
        "input_harmonic_distortion",
        "total harmonic distortion thd input current percentage ieee 519",
        ["total harmonic distortion", "thd", "harmonic distortion"],
    ),
    "efficiency": (
        "equipment_efficiency_pct",
        "minimum full-load efficiency double conversion energy efficiency percent",
        ["double conversion efficiency", "full-load efficiency", "efficiency"],
    ),
    "static_pressure": (
        "external_static_pressure",
        "external static pressure fan airflow pascals kpa crah",
        ["external static pressure", "static pressure"],
    ),
    "acoustic_level": (
        "acoustic_noise_limit",
        "sound pressure level acoustic attenuation noise limit dba at 7m",
        ["acoustic", "sound pressure", "noise limit", "dba"],
    ),
    "frequency": (
        "system_frequency_hz",
        "nominal system frequency hertz hz 50hz 60hz",
        ["system frequency", "nominal frequency", "frequency"],
    ),
}

_PARAM_NAMES = list(PARAMETER_DESCRIPTORS.keys())
_PARAM_TEXTS = [PARAMETER_DESCRIPTORS[p][1] for p in _PARAM_NAMES]
_PARAM_VEC = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True)
_PARAM_MATRIX = _PARAM_VEC.fit_transform(_PARAM_TEXTS)

_CLAUSE_START_RE = re.compile(
    r"^(?:Section\s+|Clause\s+|MEP-|ADD-|\[)?(\d+(?:\.\d+)+|\d+\.\d+)(?:\])?\s*[:\-\|\s]",
    re.IGNORECASE,
)

_QTY_RE = re.compile(
    r"([-+]?\d+(?:,\d{3})*(?:\.\d+)?)\s*"
    r"(kAIC|kA|kVA|MVA|kVrms|kV|kWth|kW|MW|tons?|TR|degC|degF|°C|°F|mins?|hrs?|cycles|Hz|Pa|kPa|dB\(A\)|dBA|VDC|VAC|Amps|V|A|%)"
    r"(?=$|[\s\.,;:)\]])",
    re.IGNORECASE,
)

_NEMA_RE = re.compile(r"\bNEMA\s*(?:Type\s*)?(12|3R|4X|4|1)\b", re.IGNORECASE)


def sanitize_untrusted_text(text: str) -> str:
    """Strip non-printable control characters from untrusted uploaded document text."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)


def read_document_pages(path: Path) -> list[tuple[int, str]]:
    """Return list of (1-based page_number, canonical_text) via verified SnapshotStore."""
    snap, _ = GLOBAL_SNAPSHOT_STORE.get_or_build(path.parent, path.name, path.name)
    if snap is not None and snap.pages:
        return [(idx, sanitize_untrusted_text(txt)) for idx, txt in enumerate(snap.pages, start=1)]
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        pages: list[tuple[int, str]] = []
        with pymupdf.open(path) as doc:
            for idx, page in enumerate(doc, start=1):
                pages.append((idx, sanitize_untrusted_text(page.get_text("text"))))
        return pages
    if suffix == ".docx":
        doc = DocxDocument(str(path))
        lines = [p.text for p in doc.paragraphs if p.text.strip()]
        for tbl in doc.tables:
            for row in tbl.rows:
                lines.append(" | ".join(c.text.strip() for c in row.cells))
        return [(1, sanitize_untrusted_text("\n".join(lines)))]
    if suffix in {".txt", ".md"}:
        return [(1, sanitize_untrusted_text(path.read_text(encoding="utf-8", errors="replace")))]
    return []


@lru_cache(maxsize=4096)
def _identify_parameter(text: str) -> tuple[str, str, float]:
    """Identify canonical parameter & rating_semantic without conflating AIC/Withstand/SCCR."""
    lower = text.lower()
    norm_lower = lower.replace("_", " ").replace("-", " ")
    # Prioritize clause subject/header (before ':') to avoid false matches on boilerplate body text
    subject_part = norm_lower.split(":", 1)[0]
    for param, (semantic, _, anchors) in PARAMETER_DESCRIPTORS.items():
        if param.replace("_", " ") in norm_lower:
            return param, semantic, 0.98
        for anchor in anchors:
            if anchor in lower or anchor.replace("-", " ") in norm_lower:
                return param, semantic, 0.96

    # Semantic TF-IDF fallback restricted to the clause subject/title with strict threshold
    q_vec = _PARAM_VEC.transform([subject_part])
    sims = cosine_similarity(q_vec, _PARAM_MATRIX)[0]
    best_idx = int(np.argmax(sims))
    best_sim = float(sims[best_idx])
    if best_sim >= 0.42:
        param = _PARAM_NAMES[best_idx]
        return param, PARAMETER_DESCRIPTORS[param][0], round(min(0.92, 0.55 + best_sim * 0.45), 3)

    return "unknown_parameter", "unrecognized_semantic", 0.35


def _infer_operator(text: str, default_op: str = ">=") -> str:
    lower = text.lower()
    if any(p in lower for p in ("mandatory", "must include", "obligation: required", "is required")):
        return "required"
    if any(p in lower for p in ("optional", "may optionally omit", "discretionary", "not required")):
        return "optional"
    if any(p in lower for p in ("not less than", "minimum", "at least", "must not fall below", "no less than", ">=")):
        return ">="
    if any(p in lower for p in ("not exceed", "maximum", "at most", "no greater than", "not more than", "<=")):
        return "<="
    if any(p in lower for p in ("shall be", "nominal", " = ")):
        return "=="
    return default_op


def _infer_qualifiers(text: str) -> dict[str, Any]:
    quals: dict[str, Any] = {}
    cyc = re.search(r"(?:for\s+)?(\d+)[\s-]+cycles?", text, re.IGNORECASE)
    if cyc:
        quals["duration_cycles"] = int(cyc.group(1))
    for std in ("UL 1558", "IEEE C37.20.1", "UL 891", "UL 489", "NEC 110.10"):
        if std.lower() in text.lower():
            quals["standard"] = std
            break
    return quals


def _infer_applies_to(text: str) -> list[str]:
    lower = text.lower()
    cats: list[str] = []
    mapping = {
        "switchgear": ["switchgear", "bus", "sccr", "metering", "enclosure", "harmonic", "thd"],
        "circuit_breakers": ["breaker", "interrupting", "aic", "kaic"],
        "distribution": ["distribution", "panelboard", "switchboard", "sccr"],
        "transformers": ["transformer", "kva", "mva"],
        "ups_systems": ["ups", "uninterruptible", "battery", "harmonic", "thd", "double conversion", "efficiency"],
        "generators": ["generator", "fuel tank", "acoustic", "sound pressure", "dba"],
        "chillers": ["chiller", "cooling"],
        "crah_units": ["crah", "cooling", "static pressure"],
    }
    for cat, kws in mapping.items():
        if any(kw in lower for kw in kws):
            cats.append(cat)
    return cats or ["switchgear"]


def extract_requirements_from_document(
    path: Path,
    document_id: str,
    document_version: str,
    precedence_rank: int = 1,
    effective_date: str | None = None,
) -> list[TechnicalRequirement]:
    """Extract typed TechnicalRequirements with exact EvidenceItem source spans."""
    doc_hash = compute_file_sha256(path)
    pages = read_document_pages(path)
    reqs: list[TechnicalRequirement] = []
    req_counter = 0

    for page_num, page_text in pages:
        # Merge multi-line wrapped clauses while preserving exact contiguous character spans in page_text.
        blocks: list[tuple[str, int, int, str]] = []
        offset = 0
        cur_lines: list[str] = []
        cur_start = 0
        cur_end = 0

        def _is_non_clause_header(ln: str) -> bool:
            if not ln or ln.startswith("PART ") or ln.startswith("SYNTHETIC "):
                return True
            if re.match(r"^Page\s+\d+$", ln, re.IGNORECASE):
                return True
            return any(
                ln.startswith(pfx)
                for pfx in ("1.01 ", "1.02 ", "3.01 ", "Project ", "Synthetic ")
            )

        def _is_clause_start(ln: str) -> bool:
            return bool(
                _CLAUSE_START_RE.match(ln) or re.match(r"^(?:Section|Clause|\[|ADD-|MEP-)", ln, re.IGNORECASE)
            )

        for raw_line in page_text.splitlines(keepends=True):
            line = raw_line.strip()
            line_start = offset
            line_end = offset + len(raw_line.rstrip("\r\n"))
            offset += len(raw_line)

            if _is_non_clause_header(line):
                if cur_lines:
                    raw_span = page_text[cur_start:cur_end].strip()
                    blocks.append((" ".join(cur_lines), cur_start, cur_start + len(raw_span), raw_span))
                    cur_lines = []
                continue

            if _is_clause_start(line):
                if cur_lines:
                    raw_span = page_text[cur_start:cur_end].strip()
                    blocks.append((" ".join(cur_lines), cur_start, cur_start + len(raw_span), raw_span))
                cur_lines = [line]
                cur_start = line_start + (len(raw_line) - len(raw_line.lstrip()))
                cur_end = line_end
            elif cur_lines:
                cur_lines.append(line)
                cur_end = line_end

        if cur_lines:
            raw_span = page_text[cur_start:cur_end].strip()
            blocks.append((" ".join(cur_lines), cur_start, cur_start + len(raw_span), raw_span))

        for line, line_start, line_end, exact_quote in blocks:
            m_clause = _CLAUSE_START_RE.match(line)
            if not m_clause and not re.match(r"^(?:Section|Clause|\[|ADD-|MEP-)", line, re.IGNORECASE):
                continue

            clause_num = ""
            if m_clause:
                clause_num = m_clause.group(1)
            else:
                m_alt = re.search(r"(\d+(?:\.\d+)+)", line)
                if m_alt:
                    clause_num = m_alt.group(1)

            param, semantic, conf = _identify_parameter(line)
            if param == "unknown_parameter":
                if not _QTY_RE.search(line):
                    continue

            op = _infer_operator(line)
            quals = _infer_qualifiers(line)
            applies_to = _infer_applies_to(line)

            val: float | str | bool | None = None
            unit: str | None = None
            canon_val: float | str | bool | None = None
            canon_unit: str | None = None

            if op in ("required", "optional"):
                val = op == "required"
                canon_val = val
            else:
                nema_m = _NEMA_RE.search(line)
                if param == "enclosure_nema_type" and nema_m:
                    val = f"NEMA {nema_m.group(1).upper()}"
                    canon_val = val
                    op = "in"
                else:
                    qty_matches = list(_QTY_RE.finditer(line))
                    chosen_m = None
                    for qm in qty_matches:
                        if qm.group(2).lower() not in ("cycle", "cycles"):
                            chosen_m = qm
                            break
                    if chosen_m is None and qty_matches:
                        chosen_m = qty_matches[0]
                    if chosen_m:
                        val = float(chosen_m.group(1).replace(",", ""))
                        unit = chosen_m.group(2)
                        norm = normalize_quantity(val, unit, param)
                        if norm is not None:
                            canon_val = norm.canonical_value
                            canon_unit = norm.canonical_unit

            # Locate exact verbatim span inside page_text (supports both single-line and wrapped multi-line clauses)
            q_start = page_text.find(exact_quote, max(0, line_start - 5))
            if q_start >= 0:
                q_end = q_start + len(exact_quote)
                quote_str = exact_quote
            else:
                q_start = line_start
                q_end = line_end
                quote_str = exact_quote

            req_counter += 1
            ev = EvidenceItem(
                document_id=document_id,
                document_version=document_version,
                filename=path.name,
                page=page_num,
                char_start=q_start,
                char_end=q_end,
                quote=quote_str,
                role="extracted_requirement",
                document_hash=doc_hash,
                extraction_method="pymupdf_clause_parser",
                claimed_value=val,
            )
            reqs.append(
                TechnicalRequirement(
                    requirement_id=f"{document_id}-REQ-{req_counter:03d}",
                    clause_number=clause_num,
                    clause_title=line.split(":")[0][:60],
                    parameter=param,
                    rating_semantic=semantic,
                    operator=op,  # type: ignore[arg-type]
                    value=val,
                    unit=unit,
                    canonical_value=canon_val,
                    canonical_unit=canon_unit,
                    qualifiers=quals,
                    applies_to=applies_to,
                    conditions=[],
                    document_id=document_id,
                    document_version=document_version,
                    precedence_rank=precedence_rank,
                    effective_date=effective_date,
                    source_span=ev,
                    confidence=conf,
                )
            )
    return reqs


def extract_datasheet_attributes(
    path: Path,
    document_id: str,
    document_version: str = "1.0",
) -> dict[str, list[EquipmentAttribute]]:
    """Extract equipment attributes from datasheets PDF keyed by equipment_id.

    Never fabricates omitted values; skips OMITTED / PENDING lines cleanly.
    """
    doc_hash = compute_file_sha256(path)
    pages = read_document_pages(path)
    by_eq: dict[str, list[EquipmentAttribute]] = {}
    current_eq: str | None = None

    for page_num, page_text in pages:
        search_cursor = 0
        for raw_line in page_text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            eq_hdr = re.match(r"^EQUIPMENT\s+([A-Za-z0-9\-_]+)\s*\|", line)
            if eq_hdr:
                current_eq = eq_hdr.group(1)
                by_eq.setdefault(current_eq, [])
                continue

            if line.startswith("-") or line.startswith("•"):
                # Attribute line: e.g. "- EQ-001 short_circuit_current_rating: 80 kA (standard=UL 1558)"
                if "DATA OMITTED" in line.upper() or "PENDING CERTIFICATION" in line.upper():
                    continue
                m_attr = re.match(
                    r"^[-•]\s*(?:([A-Za-z0-9\-_]+)\s+)?([a-zA-Z0-9_ ]+?):\s*(.+)$",
                    line,
                )
                if not m_attr:
                    continue
                eq_id = m_attr.group(1) or current_eq
                if not eq_id:
                    continue
                raw_param = m_attr.group(2).strip()
                raw_val_str = m_attr.group(3).strip()

                param, semantic, _ = _identify_parameter(raw_param)
                if param == "unknown_parameter" and raw_param in PARAMETER_DESCRIPTORS:
                    param = raw_param
                    semantic = PARAMETER_DESCRIPTORS[raw_param][0]

                quals: dict[str, Any] = {}
                m_quals = re.search(r"\(([^)]+)\)\s*$", raw_val_str)
                if m_quals:
                    for kv in m_quals.group(1).split(","):
                        if "=" in kv:
                            k, v = kv.split("=", 1)
                            k_s, v_s = k.strip(), v.strip()
                            quals[k_s] = int(v_s) if v_s.isdigit() else v_s

                val: float | str | bool
                unit: str | None = None
                canon_val: float | str | bool | None = None
                canon_unit: str | None = None

                lower_v = raw_val_str.lower()
                if lower_v.startswith("included") or lower_v == "true" or lower_v == "yes":
                    val = True
                    canon_val = True
                elif lower_v.startswith("not included") or lower_v.startswith("optional") or lower_v == "false":
                    val = False
                    canon_val = False
                else:
                    qm = _QTY_RE.search(raw_val_str)
                    if qm:
                        val = float(qm.group(1).replace(",", ""))
                        unit = qm.group(2)
                        norm = normalize_quantity(val, unit, param)
                        if norm:
                            canon_val = norm.canonical_value
                            canon_unit = norm.canonical_unit
                    else:
                        val = raw_val_str
                        canon_val = raw_val_str

                idx = page_text.find(line, search_cursor)
                if idx < 0:
                    idx = page_text.find(line)
                if idx >= 0:
                    search_cursor = idx + len(line)
                ev = EvidenceItem(
                    document_id=document_id,
                    document_version=document_version,
                    filename=path.name,
                    page=page_num,
                    char_start=idx if idx >= 0 else None,
                    char_end=(idx + len(line)) if idx >= 0 else None,
                    quote=line,
                    role="equipment_attribute",
                    document_hash=doc_hash,
                    extraction_method="pymupdf_datasheet_parser",
                    claimed_value=val,
                )
                by_eq.setdefault(eq_id, []).append(
                    EquipmentAttribute(
                        parameter=param,
                        rating_semantic=semantic,
                        value=val,
                        unit=unit,
                        canonical_value=canon_val,
                        canonical_unit=canon_unit,
                        qualifiers=quals,
                        source_document_id=document_id,
                        precedence_rank=1,
                        evidence=ev,
                    )
                )
    return by_eq
