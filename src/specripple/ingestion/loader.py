"""Project and document ingestion with security checks and exact CSV/PDF provenance."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any

from specripple.evidence_check import compute_file_sha256
from specripple.extraction.spec_parser import extract_datasheet_attributes
from specripple.schemas.evidence import EvidenceItem
from specripple.schemas.procurement import (
    DocumentRecord,
    EquipmentRecord,
    InventoryRecord,
    ProjectBundle,
    ProjectPrecedenceRule,
    PurchaseOrderRecord,
    RecoveryActionOption,
    ScheduleActivity,
    SubmittalApprovalRecord,
)

SUPPORTED_EXTENSIONS = {".pdf", ".csv", ".json", ".txt", ".md", ".docx"}


def _safe_child_path(root: Path, rel_or_name: str) -> Path:
    """Resolve path strictly inside root, blocking path traversal."""
    root_res = root.resolve()
    cand = (root_res / rel_or_name).resolve()
    if not cand.is_relative_to(root_res):
        raise ValueError(f"Unsafe path traversal detected: '{rel_or_name}'")
    return cand


def _parse_int_safe(val: Any, default: int = 0) -> int:
    if val is None or str(val).strip() == "":
        return default
    f = float(str(val).strip())
    if not math.isfinite(f):
        raise ValueError(f"Non-finite numeric value: {val}")
    return int(round(f))


def _parse_bool_safe(val: Any, default: bool = False) -> bool:
    if val is None or str(val).strip() == "":
        return default
    s = str(val).strip().lower()
    return s in {"true", "1", "yes", "y"}


def _read_csv_with_evidence(
    path: Path,
    doc_id: str,
    role: str,
) -> list[tuple[dict[str, str], EvidenceItem]]:
    doc_hash = compute_file_sha256(path)
    out: list[tuple[dict[str, str], EvidenceItem]] = []
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, start=1):
            clean = {str(k): str(v or "").strip() for k, v in row.items()}
            row_id = (
                clean.get("po_id")
                or clean.get("submittal_id")
                or clean.get("inventory_id")
                or clean.get("activity_id")
                or clean.get("action_id")
                or str(idx)
            )
            quote = " | ".join(f"{k}={v}" for k, v in clean.items())
            ev = EvidenceItem(
                document_id=doc_id,
                document_version="1.0",
                filename=path.name,
                row_id=row_id,
                quote=quote,
                role=role,
                document_hash=doc_hash,
                extraction_method="csv_dict_reader",
            )
            out.append((clean, ev))
    return out


def ingest_project_directory(
    project_dir: Path,
    max_upload_bytes: int = 25 * 1024 * 1024,
) -> tuple[ProjectBundle, dict[str, str]]:
    """Ingest a project directory into a typed ProjectBundle + filepath lookup map."""
    if not project_dir.is_dir():
        raise FileNotFoundError(f"Project directory does not exist: {project_dir}")

    meta_path = _safe_child_path(project_dir, "project_meta.json")
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    else:
        meta = {
            "project_id": project_dir.name,
            "project_name": project_dir.name,
            "synthetic": False,
            "documents": [],
        }

    docs_dir = _safe_child_path(project_dir, "documents")
    if not docs_dir.is_dir():
        docs_dir = project_dir

    documents: list[DocumentRecord] = []
    filepath_map: dict[str, str] = {}

    # Register from meta or discover files
    raw_docs = meta.get("documents", [])
    if not raw_docs:
        for p in sorted(docs_dir.iterdir()):
            if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS:
                raw_docs.append(
                    {
                        "document_id": f"{meta['project_id']}-{p.stem}",
                        "document_type": _infer_doc_type(p.name),
                        "filename": p.name,
                        "filepath": str(p.relative_to(project_dir)),
                    }
                )

    for d in raw_docs:
        rel_fp = d.get("filepath") or d["filename"]
        resolved = _safe_child_path(project_dir, rel_fp)
        if not resolved.is_file():
            resolved = _safe_child_path(docs_dir, d["filename"])
        if resolved.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise ValueError(f"Unsupported file extension: {resolved.suffix}")
        if resolved.stat().st_size > max_upload_bytes:
            raise ValueError(f"File exceeds upload limit ({max_upload_bytes} bytes): {resolved.name}")

        doc_hash = compute_file_sha256(resolved)
        doc_rec = DocumentRecord(
            document_id=d["document_id"],
            document_type=d["document_type"],
            filename=resolved.name,
            filepath=str(resolved.relative_to(project_dir.resolve())),
            document_version=d.get("document_version", "1.0"),
            document_hash=doc_hash,
            effective_date=d.get("effective_date"),
            precedence_rank=int(d.get("precedence_rank", 1)),
            scope=list(d.get("scope", ["all"])),
            synthetic=bool(d.get("synthetic", meta.get("synthetic", False))),
            generator_seed=d.get("generator_seed"),
            page_count=int(d.get("page_count", 1)),
        )
        documents.append(doc_rec)
        filepath_map[doc_rec.document_id] = str(resolved.relative_to(project_dir.resolve()))

    # Equipment catalog + datasheet extraction
    eq_by_id: dict[str, EquipmentRecord] = {}
    for eq_m in meta.get("equipment_catalog", []):
        eq_by_id[eq_m["equipment_id"]] = EquipmentRecord(
            equipment_id=eq_m["equipment_id"],
            name=eq_m["name"],
            category=eq_m["category"],
            manufacturer=eq_m.get("manufacturer", "Unknown"),
            model_number=eq_m.get("model_number", ""),
            is_substitution_candidate=bool(eq_m.get("is_substitution_candidate", False)),
            synthetic=bool(meta.get("synthetic", False)),
        )

    for d in documents:
        if d.document_type == "datasheet":
            ds_path = _safe_child_path(project_dir, d.filepath)
            attrs_map = extract_datasheet_attributes(ds_path, d.document_id, d.document_version)
            for eq_id, attrs in attrs_map.items():
                if eq_id not in eq_by_id:
                    eq_by_id[eq_id] = EquipmentRecord(
                        equipment_id=eq_id,
                        name=eq_id,
                        category="unknown",
                        manufacturer="Uploaded Datasheet",
                        model_number="",
                        synthetic=d.synthetic,
                    )
                eq_by_id[eq_id].attributes.extend(attrs)
                eq_by_id[eq_id].evidence.extend(a.evidence for a in attrs)

    purchase_orders: list[PurchaseOrderRecord] = []
    submittals: list[SubmittalApprovalRecord] = []
    inventory: list[InventoryRecord] = []
    schedule: list[ScheduleActivity] = []
    recovery_options: list[RecoveryActionOption] = []
    precedence_rules: list[ProjectPrecedenceRule] = []
    compound_constraints: list[dict[str, Any]] = []

    for d in documents:
        fpath = _safe_child_path(project_dir, d.filepath)
        if d.document_type == "purchase_order":
            for row, ev in _read_csv_with_evidence(fpath, d.document_id, "purchase_order_line"):
                eq_id = row["equipment_id"]
                if eq_id not in eq_by_id:
                    eq_by_id[eq_id] = EquipmentRecord(
                        equipment_id=eq_id,
                        name=eq_id,
                        category=row.get("equipment_category", "switchgear"),
                        manufacturer=row.get("supplier", "Unknown"),
                        model_number="",
                        synthetic=d.synthetic,
                    )
                else:
                    if row.get("equipment_category") and eq_by_id[eq_id].category in {"unknown", ""}:
                        eq_by_id[eq_id].category = row["equipment_category"]
                    if row.get("supplier") and eq_by_id[eq_id].manufacturer == "Uploaded Datasheet":
                        eq_by_id[eq_id].manufacturer = row["supplier"]
                purchase_orders.append(
                    PurchaseOrderRecord(
                        po_id=row["po_id"],
                        po_number=row.get("po_number", row["po_id"]),
                        supplier=row.get("supplier", "Unknown"),
                        equipment_id=eq_id,
                        equipment_category=row.get("equipment_category", "switchgear"),
                        quantity=_parse_int_safe(row.get("quantity"), 1),
                        unit_cost_cents=_parse_int_safe(row.get("unit_cost_cents"), 0),
                        total_cost_cents=_parse_int_safe(row.get("total_cost_cents"), 0),
                        committed_delivery_day=_parse_int_safe(row.get("committed_delivery_day"), 60),
                        status=row.get("status", "ISSUED"),  # type: ignore[arg-type]
                        amendment_allowed=_parse_bool_safe(row.get("amendment_allowed"), True),
                        evidence=[ev],
                        synthetic=d.synthetic,
                    )
                )
        elif d.document_type == "submittal_register":
            for row, ev in _read_csv_with_evidence(fpath, d.document_id, "approval_record"):
                submittals.append(
                    SubmittalApprovalRecord(
                        submittal_id=row["submittal_id"],
                        equipment_id=row["equipment_id"],
                        po_id=row.get("po_id") or None,
                        status=row.get("status", "PENDING"),  # type: ignore[arg-type]
                        approved_spec_version=row.get("approved_spec_version", "1.0"),
                        approval_date=row.get("approval_date") or None,
                        invalidated_by_material_change=_parse_bool_safe(
                            row.get("invalidated_by_material_change"), True
                        ),
                        revalidation_lead_days=_parse_int_safe(row.get("revalidation_lead_days"), 7),
                        evidence=[ev],
                    )
                )
        elif d.document_type == "inventory":
            for row, ev in _read_csv_with_evidence(fpath, d.document_id, "inventory_record"):
                inventory.append(
                    InventoryRecord(
                        inventory_id=row["inventory_id"],
                        equipment_id=row["equipment_id"],
                        equipment_category=row.get("equipment_category", "switchgear"),
                        quantity_available=_parse_int_safe(row.get("quantity_available"), 0),
                        allocated_to_po_id=row.get("allocated_to_po_id") or None,
                        location=row.get("location", "Warehouse"),
                        unit_value_cents=_parse_int_safe(row.get("unit_value_cents"), 0),
                        delivery_days=_parse_int_safe(row.get("delivery_days"), 5),
                        evidence=[ev],
                    )
                )
        elif d.document_type == "schedule":
            for row, ev in _read_csv_with_evidence(fpath, d.document_id, "schedule_activity"):
                preds = [p.strip() for p in row.get("predecessors", "").split(";") if p.strip()]
                schedule.append(
                    ScheduleActivity(
                        activity_id=row["activity_id"],
                        name=row.get("name", row["activity_id"]),
                        activity_type=row.get("activity_type", "INSTALLATION"),  # type: ignore[arg-type]
                        duration_days=_parse_int_safe(row.get("duration_days"), 0),
                        predecessors=preds,
                        linked_po_id=row.get("linked_po_id") or None,
                        linked_equipment_id=row.get("linked_equipment_id") or None,
                        is_milestone=_parse_bool_safe(row.get("is_milestone"), False),
                        evidence=[ev],
                    )
                )
        elif d.document_type == "recovery_catalog":
            for row, ev in _read_csv_with_evidence(fpath, d.document_id, "recovery_option"):
                reqs = [r.strip() for r in row.get("resolves_requirements", "").split(";") if r.strip()]
                deps = [x.strip() for x in row.get("depends_on_action_ids", "").split(";") if x.strip()]
                raw_deliv = row.get("delivery_day_override")
                deliv_ov = _parse_int_safe(raw_deliv) if raw_deliv else None
                sat_qty = _parse_int_safe(row.get("satisfies_quantity")) if row.get("satisfies_quantity") else None
                recovery_options.append(
                    RecoveryActionOption(
                        action_id=row["action_id"],
                        action_type=row["action_type"],  # type: ignore[arg-type]
                        title=row["title"],
                        target_po_id=row.get("target_po_id") or None,
                        target_equipment_id=row.get("target_equipment_id") or None,
                        replacement_equipment_id=row.get("replacement_equipment_id") or None,
                        inventory_id=row.get("inventory_id") or None,
                        affected_activity_id=row.get("affected_activity_id") or None,
                        direct_cost_cents=_parse_int_safe(row.get("direct_cost_cents"), 0),
                        disruption_cost_cents=_parse_int_safe(row.get("disruption_cost_cents"), 0),
                        lead_time_days=_parse_int_safe(row.get("lead_time_days"), 0),
                        delivery_day_override=deliv_ov,
                        requires_engineering_approval=_parse_bool_safe(row.get("requires_engineering_approval"), False),
                        approval_granted=_parse_bool_safe(row.get("approval_granted"), True),
                        is_safety_critical_waiver=_parse_bool_safe(row.get("is_safety_critical_waiver"), False),
                        resolves_requirements=reqs,
                        satisfies_quantity=sat_qty,
                        mutually_exclusive_group=row.get("mutually_exclusive_group") or None,
                        depends_on_action_ids=deps,
                        supplier_available=_parse_bool_safe(row.get("supplier_available"), True),
                        resource_units_required=_parse_int_safe(row.get("resource_units_required"), 0),
                        evidence=[ev],
                    )
                )
        elif d.document_type == "precedence_rules":
            raw_prec = json.loads(fpath.read_text(encoding="utf-8"))
            prec_hash = compute_file_sha256(fpath)
            for pr in raw_prec.get("precedence_rules", []):
                ev = EvidenceItem(
                    document_id=d.document_id,
                    filename=fpath.name,
                    quote=pr.get("description", ""),
                    role="precedence_rule",
                    document_hash=prec_hash,
                    extraction_method="json_rule_loader",
                )
                precedence_rules.append(
                    ProjectPrecedenceRule(
                        rule_id=pr["rule_id"],
                        higher_authority=pr["higher_authority"],
                        lower_authority=pr["lower_authority"],
                        scope=pr.get("scope", "all"),
                        description=pr.get("description", ""),
                        evidence=ev,
                    )
                )
            compound_constraints.extend(raw_prec.get("compound_constraints", []))

    bundle = ProjectBundle(
        project_id=meta["project_id"],
        project_name=meta.get("project_name", meta["project_id"]),
        synthetic=bool(meta.get("synthetic", False)),
        generator_seed=meta.get("generator_seed"),
        budget_cap_cents=int(meta.get("budget_cap_cents", 50_000_000)),
        daily_delay_cost_cents=int(meta.get("daily_delay_cost_cents", 2_500_000)),
        available_crew_units=int(meta.get("available_crew_units", 10)),
        baseline_completion_day=int(meta.get("baseline_completion_day", 120)),
        documents=documents,
        equipment=list(eq_by_id.values()),
        purchase_orders=purchase_orders,
        submittals=submittals,
        inventory=inventory,
        schedule=schedule,
        recovery_options=recovery_options,
        precedence_rules=precedence_rules,
        compound_constraints=compound_constraints,
    )
    return bundle, filepath_map


def _infer_doc_type(filename: str) -> str:
    low = filename.lower()
    if "rev1" in low or "orig" in low:
        return "spec_original"
    if "rev2" in low or "revised" in low:
        return "spec_revised"
    if "addendum" in low:
        return "addendum"
    if "datasheet" in low:
        return "datasheet"
    if "purchase_order" in low or low.startswith("po"):
        return "purchase_order"
    if "submittal" in low:
        return "submittal_register"
    if "inventory" in low:
        return "inventory"
    if "schedule" in low:
        return "schedule"
    if "recovery" in low:
        return "recovery_catalog"
    if "precedence" in low:
        return "precedence_rules"
    return "spec_revised"
