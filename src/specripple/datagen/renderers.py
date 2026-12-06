"""Render synthetic TruthWorld instances into realistic PDFs, CSVs, and isolated ground truth."""

from __future__ import annotations

import csv
import json
import textwrap
from pathlib import Path
from typing import Any

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from specripple.datagen.catalog import format_clause_sentence
from specripple.datagen.world import ClauseTruth, TruthWorld
from specripple.evidence_check import compute_file_sha256


def _render_text_pdf(path: Path, title: str, subtitle: str, lines: list[str]) -> int:
    """Render a multi-page engineering PDF with clean canonical lines for exact extraction."""
    c = canvas.Canvas(str(path), pagesize=letter)
    width, height = letter
    page_num = 1

    def draw_header(pnum: int) -> float:
        c.setFont("Helvetica-Bold", 13)
        c.drawString(54, height - 48, title)
        c.setFont("Helvetica", 9)
        c.drawString(54, height - 63, subtitle)
        c.line(54, height - 70, width - 54, height - 70)
        c.setFont("Helvetica-Oblique", 8)
        c.drawString(54, 34, "SYNTHETIC ENGINEERING DOCUMENT — GENERATED FOR SPECRIPPLE BENCHMARKING")
        c.drawRightString(width - 54, 34, f"Page {pnum}")
        return float(height - 92)

    y = draw_header(page_num)
    c.setFont("Helvetica", 9.5)

    for line in lines:
        wrapped_parts = textwrap.wrap(line, width=102) or [""]
        for wline in wrapped_parts:
            if y < 60:
                c.showPage()
                page_num += 1
                y = draw_header(page_num)
                c.setFont("Helvetica", 9.5)
            if line.startswith("PART ") or line.startswith("EQUIPMENT "):
                c.setFont("Helvetica-Bold", 10)
                c.drawString(54, y, wline)
                c.setFont("Helvetica", 9.5)
            else:
                c.drawString(54, y, wline)
            y -= 14

    c.save()
    return page_num


def _format_clause_line(clause: ClauseTruth, family: str) -> str:
    val = clause.value
    if isinstance(val, float) and val.is_integer():
        val_str = str(int(val))
    else:
        val_str = str(val)
    return format_clause_sentence(
        family=family,
        clause_num=clause.clause_number,
        spec=clause.spec,
        value_str=val_str,
        unit_str=clause.unit,
        operator=clause.operator,
        editorial_variant=clause.editorial_variant,
        condition_text=clause.condition_text,
    )


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow(r)


def render_world_to_disk(
    world: TruthWorld,
    datasets_root: Path,
    ground_truth_root: Path,
) -> dict[str, Any]:
    """Render all documents for a TruthWorld and save isolated ground truth."""
    proj_dir = datasets_root / world.split / world.project_id
    docs_dir = proj_dir / "documents"
    docs_dir.mkdir(parents=True, exist_ok=True)

    # 1. Original Spec PDF
    orig_lines = [
        "PART 1 - GENERAL",
        "1.01 SCOPE: Furnishing, factory testing, and delivery of engineered equipment packages.",
        "1.02 STANDARDS: Reference IEEE C37.20.1, UL 1558, and NEC 110.10 where applicable.",
        "PART 2 - PRODUCTS AND PERFORMANCE RATINGS",
    ]
    for cl in world.orig_clauses:
        orig_lines.append(_format_clause_line(cl, world.template_family))
    orig_lines.append("PART 3 - EXECUTION AND SUBMITTALS")
    orig_lines.append("3.01 SUBMITTALS: Certified factory test reports required prior to shipment.")

    spec1_path = docs_dir / "spec_rev1.pdf"
    p1 = _render_text_pdf(
        spec1_path,
        f"{world.project_name} — Base Specification (Rev 1.0)",
        f"Project ID: {world.project_id} | Division 26/23 Synthetic Engineering Spec | Rev 1.0",
        orig_lines,
    )

    # 2. Revised Spec PDF (clauses may be reordered!)
    rev_lines = [
        "PART 1 - GENERAL",
        "1.01 REVISION NOTICE: Updated project performance specification Rev 2.0.",
        "1.02 SUBMITTAL CONTROL: All prior approvals subject to revision compliance review.",
        "PART 2 - PRODUCTS AND PERFORMANCE RATINGS",
    ]
    # Reorder clauses slightly in rev2 to test clause-order invariance
    reordered_rev = list(world.rev_clauses)
    if len(reordered_rev) >= 2:
        reordered_rev[0], reordered_rev[1] = reordered_rev[1], reordered_rev[0]
    for cl in reordered_rev:
        rev_lines.append(_format_clause_line(cl, world.template_family))
    rev_lines.append("PART 3 - EXECUTION AND FIELD TESTING")
    rev_lines.append("3.01 FIELD ACCEPTANCE: Commissioning shall verify rating nameplate conformity.")

    spec2_path = docs_dir / "spec_rev2.pdf"
    p2 = _render_text_pdf(
        spec2_path,
        f"{world.project_name} — Revised Specification (Rev 2.0)",
        f"Project ID: {world.project_id} | Revised Engineering Specification | Rev 2.0",
        rev_lines,
    )

    docs_meta: list[dict[str, Any]] = [
        {
            "document_id": f"{world.project_id}-spec-rev1",
            "document_type": "spec_original",
            "filename": "spec_rev1.pdf",
            "filepath": "documents/spec_rev1.pdf",
            "document_version": "1.0",
            "document_hash": compute_file_sha256(spec1_path),
            "effective_date": "2026-09-01",
            "precedence_rank": 1,
            "scope": ["all"],
            "synthetic": True,
            "generator_seed": world.seed,
            "page_count": p1,
        },
        {
            "document_id": f"{world.project_id}-spec-rev2",
            "document_type": "spec_revised",
            "filename": "spec_rev2.pdf",
            "filepath": "documents/spec_rev2.pdf",
            "document_version": "2.0",
            "document_hash": compute_file_sha256(spec2_path),
            "effective_date": "2026-11-15",
            "precedence_rank": 2,
            "scope": ["all"],
            "synthetic": True,
            "generator_seed": world.seed,
            "page_count": p2,
        },
    ]

    # 3. Optional Addendum PDF
    if world.addendum_clauses:
        add_lines = [
            "PART 1 - ENGINEERING ADDENDUM 01",
            "1.01 PURPOSE: Supplemental clarifications and mandatory modifications post-Rev 2.0.",
            "PART 2 - MODIFIED REQUIREMENTS",
        ]
        for cl in world.addendum_clauses:
            add_lines.append(_format_clause_line(cl, world.template_family))
        add_path = docs_dir / "addendum_01.pdf"
        pa = _render_text_pdf(
            add_path,
            f"{world.project_name} — Engineering Addendum 01",
            f"Project ID: {world.project_id} | Addendum 01 | Effective 2026-11-22",
            add_lines,
        )
        docs_meta.append(
            {
                "document_id": f"{world.project_id}-addendum-01",
                "document_type": "addendum",
                "filename": "addendum_01.pdf",
                "filepath": "documents/addendum_01.pdf",
                "document_version": "ADD-01",
                "document_hash": compute_file_sha256(add_path),
                "effective_date": "2026-11-22",
                "precedence_rank": 3 if world.precedence_rules else 2,
                "scope": ["switchgear"],
                "synthetic": True,
                "generator_seed": world.seed,
                "page_count": pa,
            }
        )

    # 4. Equipment Datasheets PDF (respecting withheld_params!)
    ds_lines: list[str] = ["PART 1 - CERTIFIED EQUIPMENT SUBMITTAL DATASHEETS (SYNTHETIC)"]
    for eq in world.equipment:
        ds_lines.append(
            f"EQUIPMENT {eq.equipment_id} | {eq.name} | Category: {eq.category} | "
            f"Mfr: {eq.manufacturer} | Model: {eq.model_number}"
        )
        for param_name, (val, unit, quals) in eq.actual_attrs.items():
            if param_name in eq.withheld_params:
                ds_lines.append(
                    f"  - {eq.equipment_id} {param_name}: [DATA OMITTED IN VENDOR SUBMITTAL — PENDING CERTIFICATION]"
                )
                continue
            qual_str = ", ".join(f"{k}={v}" for k, v in quals.items()) if quals else "standard"
            if isinstance(val, bool):
                v_disp = "Included (Modbus TCP)" if val else "Not Included (Optional)"
                ds_lines.append(f"  - {eq.equipment_id} {param_name}: {v_disp}")
            else:
                v_disp = str(int(val)) if isinstance(val, float) and val.is_integer() else str(val)
                ds_lines.append(f"  - {eq.equipment_id} {param_name}: {v_disp} {unit} ({qual_str})")
        ds_lines.append("")

    ds_path = docs_dir / "datasheets.pdf"
    pds = _render_text_pdf(
        ds_path,
        f"{world.project_name} — Equipment Datasheets & Submittal Package",
        f"Project ID: {world.project_id} | Synthetic Vendor Technical Submittals",
        ds_lines,
    )
    docs_meta.append(
        {
            "document_id": f"{world.project_id}-datasheets",
            "document_type": "datasheet",
            "filename": "datasheets.pdf",
            "filepath": "documents/datasheets.pdf",
            "document_version": "1.0",
            "document_hash": compute_file_sha256(ds_path),
            "effective_date": "2026-10-10",
            "precedence_rank": 1,
            "scope": ["all"],
            "synthetic": True,
            "generator_seed": world.seed,
            "page_count": pds,
        }
    )

    # 5. CSVs
    po_path = docs_dir / "purchase_orders.csv"
    _write_csv(
        po_path,
        [
            "po_id",
            "po_number",
            "supplier",
            "equipment_id",
            "equipment_category",
            "quantity",
            "unit_cost_cents",
            "total_cost_cents",
            "committed_delivery_day",
            "status",
            "amendment_allowed",
        ],
        world.purchase_orders,
    )
    docs_meta.append(
        {
            "document_id": f"{world.project_id}-po",
            "document_type": "purchase_order",
            "filename": "purchase_orders.csv",
            "filepath": "documents/purchase_orders.csv",
            "document_version": "1.0",
            "document_hash": compute_file_sha256(po_path),
            "synthetic": True,
            "generator_seed": world.seed,
        }
    )

    sub_path = docs_dir / "submittal_register.csv"
    _write_csv(
        sub_path,
        [
            "submittal_id",
            "equipment_id",
            "po_id",
            "status",
            "approved_spec_version",
            "approval_date",
            "invalidated_by_material_change",
            "revalidation_lead_days",
        ],
        world.submittals,
    )
    docs_meta.append(
        {
            "document_id": f"{world.project_id}-submittals",
            "document_type": "submittal_register",
            "filename": "submittal_register.csv",
            "filepath": "documents/submittal_register.csv",
            "document_version": "1.0",
            "document_hash": compute_file_sha256(sub_path),
            "synthetic": True,
            "generator_seed": world.seed,
        }
    )

    inv_path = docs_dir / "inventory.csv"
    _write_csv(
        inv_path,
        [
            "inventory_id",
            "equipment_id",
            "equipment_category",
            "quantity_available",
            "allocated_to_po_id",
            "location",
            "unit_value_cents",
            "delivery_days",
        ],
        world.inventory,
    )
    docs_meta.append(
        {
            "document_id": f"{world.project_id}-inventory",
            "document_type": "inventory",
            "filename": "inventory.csv",
            "filepath": "documents/inventory.csv",
            "document_version": "1.0",
            "document_hash": compute_file_sha256(inv_path),
            "synthetic": True,
            "generator_seed": world.seed,
        }
    )

    sched_rows = []
    for act in world.schedule:
        r = dict(act)
        r["predecessors"] = ";".join(act["predecessors"])
        sched_rows.append(r)
    sched_path = docs_dir / "schedule.csv"
    _write_csv(
        sched_path,
        [
            "activity_id",
            "name",
            "activity_type",
            "duration_days",
            "predecessors",
            "linked_po_id",
            "linked_equipment_id",
            "is_milestone",
        ],
        sched_rows,
    )
    docs_meta.append(
        {
            "document_id": f"{world.project_id}-schedule",
            "document_type": "schedule",
            "filename": "schedule.csv",
            "filepath": "documents/schedule.csv",
            "document_version": "1.0",
            "document_hash": compute_file_sha256(sched_path),
            "synthetic": True,
            "generator_seed": world.seed,
        }
    )

    rec_rows = []
    for opt in world.recovery_options:
        r = dict(opt)
        r["resolves_requirements"] = ";".join(opt["resolves_requirements"])
        r["depends_on_action_ids"] = ";".join(opt["depends_on_action_ids"])
        rec_rows.append(r)
    rec_path = docs_dir / "recovery_catalog.csv"
    _write_csv(
        rec_path,
        [
            "action_id",
            "action_type",
            "title",
            "target_po_id",
            "target_equipment_id",
            "replacement_equipment_id",
            "inventory_id",
            "affected_activity_id",
            "direct_cost_cents",
            "disruption_cost_cents",
            "lead_time_days",
            "delivery_day_override",
            "requires_engineering_approval",
            "approval_granted",
            "is_safety_critical_waiver",
            "resolves_requirements",
            "satisfies_quantity",
            "mutually_exclusive_group",
            "depends_on_action_ids",
            "supplier_available",
            "resource_units_required",
        ],
        rec_rows,
    )
    docs_meta.append(
        {
            "document_id": f"{world.project_id}-recovery",
            "document_type": "recovery_catalog",
            "filename": "recovery_catalog.csv",
            "filepath": "documents/recovery_catalog.csv",
            "document_version": "1.0",
            "document_hash": compute_file_sha256(rec_path),
            "synthetic": True,
            "generator_seed": world.seed,
        }
    )

    # 6. Precedence rules & compound constraints (project rules, NOT ground truth!)
    prec_path = docs_dir / "precedence_rules.json"
    prec_path.write_text(
        json.dumps(
            {
                "precedence_rules": world.precedence_rules,
                "compound_constraints": world.compound_constraints,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    docs_meta.append(
        {
            "document_id": f"{world.project_id}-precedence",
            "document_type": "precedence_rules",
            "filename": "precedence_rules.json",
            "filepath": "documents/precedence_rules.json",
            "document_version": "1.0",
            "document_hash": compute_file_sha256(prec_path),
            "synthetic": True,
            "generator_seed": world.seed,
        }
    )

    # 7. Public runtime project_meta.json (ZERO ground-truth labels!)
    meta = {
        "project_id": world.project_id,
        "project_name": world.project_name,
        "synthetic": True,
        "generator_seed": world.seed,
        "budget_cap_cents": world.budget_cap_cents,
        "daily_delay_cost_cents": world.daily_delay_cost_cents,
        "available_crew_units": world.available_crew_units,
        "baseline_completion_day": world.baseline_completion_day,
        "equipment_catalog": [
            {
                "equipment_id": eq.equipment_id,
                "name": eq.name,
                "category": eq.category,
                "manufacturer": eq.manufacturer,
                "model_number": eq.model_number,
                "is_substitution_candidate": eq.is_substitution_candidate,
            }
            for eq in world.equipment
        ],
        "documents": docs_meta,
    }
    (proj_dir / "project_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    # 8. Isolated Ground Truth (outside datasets/)
    gt_dir = ground_truth_root / world.split
    gt_dir.mkdir(parents=True, exist_ok=True)
    gt_payload = {
        "project_id": world.project_id,
        "split": world.split,
        "seed": world.seed,
        "template_family": world.template_family,
        "expected_changes": world.expected_changes,
        "expected_evaluations": world.expected_evaluations,
        "expected_recovery": world.expected_recovery,
        "withheld_params_by_equipment": {
            eq.equipment_id: sorted(eq.withheld_params) for eq in world.equipment if eq.withheld_params
        },
    }
    (gt_dir / f"{world.project_id}.json").write_text(json.dumps(gt_payload, indent=2), encoding="utf-8")

    return {
        "project_id": world.project_id,
        "split": world.split,
        "seed": world.seed,
        "template_family": world.template_family,
    }
