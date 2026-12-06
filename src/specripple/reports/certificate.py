"""Procurement Change Decision Certificate generator (PDF + JSON).

Produces an evidence-grounded decision-support certificate directly from a
completed JobRecord and ProjectBundle. Explicitly states that it is decision
support (not formal engineering certification) and labels synthetic projects.
"""

from __future__ import annotations

import io
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from specripple.schemas.impact import ImpactIntelligenceOutput
from specripple.schemas.jobs import JobRecord
from specripple.schemas.money import cents_to_usd, format_usd
from specripple.schemas.procurement import ProjectBundle
from specripple.schemas.recovery import RecoveryIntelligenceOutput
from specripple.schemas.requirements import DeltaIntelligenceOutput


def build_decision_certificate_json(
    bundle: ProjectBundle,
    job: JobRecord,
) -> dict[str, Any]:
    """Build canonical machine-readable Decision Certificate payload from completed assessment."""
    delta = DeltaIntelligenceOutput.model_validate(job.delta_result) if job.delta_result else None
    impact = ImpactIntelligenceOutput.model_validate(job.impact_result) if job.impact_result else None
    recovery = RecoveryIntelligenceOutput.model_validate(job.recovery_result) if job.recovery_result else None

    material_changes = [
        {
            "change_id": c.change_id,
            "parameter": c.parameter,
            "rating_semantic": c.rating_semantic,
            "subtype": c.material_subtype,
            "explanation": c.explanation,
            "precedence_applied": c.precedence_applied,
        }
        for c in (delta.changes if delta else [])
        if c.change_category == "MATERIAL"
    ]
    equiv_rewrites = [
        {"change_id": c.change_id, "parameter": c.parameter, "explanation": c.explanation}
        for c in (delta.changes if delta else [])
        if c.change_category == "EQUIVALENT_REWRITE"
    ]

    violated_pos: list[dict[str, Any]] = []
    preserved_pos: list[dict[str, Any]] = []
    unresolved_items: list[dict[str, Any]] = []
    revalidation_items: list[dict[str, Any]] = []

    if impact:
        by_po: dict[str, list[Any]] = {}
        for ev in impact.evaluations:
            if ev.po_id:
                by_po.setdefault(ev.po_id, []).append(ev)
        for po in bundle.purchase_orders:
            evs = by_po.get(po.po_id, [])
            states = [e.compliance_state for e in evs]
            if "VIOLATED" in states:
                violated_pos.append(
                    {
                        "po_id": po.po_id,
                        "po_number": po.po_number,
                        "equipment_id": po.equipment_id,
                        "supplier": po.supplier,
                        "failed_requirements": [e.requirement_id for e in evs if e.compliance_state == "VIOLATED"],
                    }
                )
            elif "UNRESOLVED" in states:
                unresolved_items.append(
                    {
                        "po_id": po.po_id,
                        "po_number": po.po_number,
                        "equipment_id": po.equipment_id,
                        "reasons": [
                            e.finding.escalation.reason
                            for e in evs
                            if e.compliance_state == "UNRESOLVED" and e.finding.escalation
                        ],
                    }
                )
            elif "SATISFIED" in states:
                preserved_pos.append(
                    {
                        "po_id": po.po_id,
                        "po_number": po.po_number,
                        "equipment_id": po.equipment_id,
                        "supplier": po.supplier,
                    }
                )

            if any(e.revalidation_required for e in evs):
                revalidation_items.append(
                    {
                        "po_id": po.po_id,
                        "submittal_id": next((e.submittal_id for e in evs if e.submittal_id), None),
                        "compliance_state": "VIOLATED"
                        if "VIOLATED" in states
                        else ("UNRESOLVED" if "UNRESOLVED" in states else "SATISFIED"),
                    }
                )

    rec_plan = None
    alt_plans: list[dict[str, Any]] = []
    if recovery:
        for p in recovery.pareto_frontier:
            p_dict = {
                "plan_id": p.plan_id,
                "is_recommended": p.is_recommended,
                "actions": p.selected_action_titles,
                "direct_cost_cents": p.direct_cost_cents,
                "disruption_cost_cents": p.disruption_cost_cents,
                "direct_plus_disruption_usd": cents_to_usd(p.direct_cost_cents + p.disruption_cost_cents),
                "delay_days": p.delay_days,
                "delay_cost_usd": cents_to_usd(p.delay_cost_cents),
                "total_impact_usd": cents_to_usd(p.total_impact_cents),
                "completion_day": p.project_completion_day,
                "constraint_checks": p.constraint_checks,
                "required_approvals": p.required_approvals,
            }
            if p.is_recommended:
                rec_plan = p_dict
            else:
                alt_plans.append(p_dict)

    return {
        "certificate_type": "SpecRipple Procurement Change Decision Certificate",
        "disclaimer": (
            "DECISION-SUPPORT REPORT ONLY — NOT FORMAL ENGINEERING CERTIFICATION. "
            "Human engineering and procurement review is required prior to contract amendment."
        ),
        "synthetic_disclosure": (
            "SYNTHETIC DEMONSTRATION PROJECT — All vendors, equipment IDs, and dollar amounts are synthetic."
            if bundle.synthetic
            else "USER-SUPPLIED PROJECT DOCUMENTS"
        ),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "project": {
            "project_id": bundle.project_id,
            "project_name": bundle.project_name,
            "synthetic": bundle.synthetic,
            "assessment_job_id": job.job_id,
            "idempotency_key": job.idempotency_key,
            "job_updated_at": job.updated_at,
        },
        "documents": [
            {
                "document_id": d.document_id,
                "type": d.document_type,
                "filename": d.filename,
                "version": d.document_version,
                "sha256": d.document_hash,
            }
            for d in bundle.documents
        ],
        "material_changes": material_changes,
        "equivalent_rewrites_filtered": equiv_rewrites,
        "affected_violated_commitments": violated_pos,
        "preserved_compliant_commitments": preserved_pos,
        "unresolved_commitments": unresolved_items,
        "rfi_drafts": [r.model_dump() for r in (impact.rfi_drafts if impact else [])],
        "administrative_revalidation_items": revalidation_items,
        "schedule_and_recovery": {
            "baseline_completion_day": bundle.baseline_completion_day,
            "recovery_status": recovery.status if recovery else "NOT_RUN",
            "readiness_status": recovery.readiness_status if recovery else "NOT_RUN",
            "partial_recovery": recovery.partial_recovery if recovery else False,
            "optimality_proven": recovery.optimality_proven if recovery else False,
            "recommended_plan": rec_plan,
            "alternative_pareto_plans": alt_plans,
            "rejected_options": [
                {
                    "action_id": r.action_id,
                    "title": r.title,
                    "quoted_cost_usd": cents_to_usd(r.direct_cost_cents),
                    "violated_constraints": r.violated_constraints,
                    "reasons": r.rejection_reasons,
                }
                for r in (recovery.rejected_options if recovery else [])
            ],
            "financial_assumptions": {
                "budget_cap_cents": bundle.budget_cap_cents,
                "budget_cap_usd": cents_to_usd(bundle.budget_cap_cents),
                "daily_delay_cost_cents": bundle.daily_delay_cost_cents,
                "daily_delay_cost_usd": cents_to_usd(bundle.daily_delay_cost_cents),
                "available_crew_units": bundle.available_crew_units,
            },
        },
        "execution_metadata": {
            "delta": delta.execution_metadata if delta else {},
            "impact": impact.execution_metadata if impact else {},
            "recovery": recovery.execution_metadata if recovery else {},
            "external_api_cost_usd": 0.0,
        },
        "known_limitations": [
            "Default offline runtime parses digital PDF/DOCX/TXT/CSV only (no raster OCR).",
            "Unrecognized parameters or missing qualifiers conservatively remain UNRESOLVED.",
            "Draft RFIs require human authorization prior to external vendor dispatch.",
        ],
    }


def render_decision_certificate_pdf(cert: dict[str, Any]) -> bytes:
    """Render a professional multi-section Decision Certificate PDF from the canonical JSON payload."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=42,
        rightMargin=42,
        topMargin=42,
        bottomMargin=42,
        title=f"SpecRipple Decision Certificate — {cert['project']['project_id']}",
    )
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle(
        "SR_H1", parent=styles["Heading1"], fontSize=16, textColor=colors.HexColor("#182832"), spaceAfter=4
    )
    h2 = ParagraphStyle(
        "SR_H2",
        parent=styles["Heading2"],
        fontSize=11.5,
        textColor=colors.HexColor("#34566A"),
        spaceBefore=10,
        spaceAfter=4,
    )
    body = ParagraphStyle(
        "SR_Body", parent=styles["Normal"], fontSize=8.8, leading=11.5, textColor=colors.HexColor("#182832")
    )
    warn = ParagraphStyle(
        "SR_Warn",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#7A332C"),
        backColor=colors.HexColor("#FBEEED"),
        borderPadding=6,
    )

    story: list[Any] = []
    story.append(Paragraph("SPECRIPPLE — PROCUREMENT CHANGE DECISION CERTIFICATE", h1))
    story.append(Paragraph(f"<b>{cert['disclaimer']}</b>", warn))
    story.append(Spacer(1, 6))
    pid = cert["project"]["project_id"]
    pname = cert["project"]["project_name"]
    story.append(
        Paragraph(
            f"<b>Provenance Notice:</b> {cert['synthetic_disclosure']}<br/>"
            f"<b>Project:</b> {pname} (<font face='Courier'>{pid}</font>) | "
            f"<b>Job ID:</b> <font face='Courier'>{cert['project']['assessment_job_id']}</font> | "
            f"<b>Generated:</b> {cert['generated_at_utc']}",
            body,
        )
    )

    # 1. Material Changes
    story.append(Paragraph("1. Material Engineering Changes & Filtered Equivalent Rewrites", h2))
    chg_rows = [["Change ID", "Parameter (Semantic)", "Subtype", "Summary"]]
    for mc in cert["material_changes"]:
        chg_rows.append(
            [mc["change_id"], f"{mc['parameter']} ({mc['rating_semantic']})", mc["subtype"], mc["explanation"][:95]]
        )
    for eq in cert["equivalent_rewrites_filtered"]:
        chg_rows.append([eq["change_id"], eq["parameter"], "EQUIV_REWRITE", eq["explanation"][:95]])
    t_chg = Table(chg_rows, colWidths=[62, 145, 88, 232])
    t_chg.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#182832")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 7.8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D6D4CC")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story.append(t_chg)

    # 2. Commitments Breakdown
    story.append(Paragraph("2. Procurement Commitment Compliance Summary", h2))
    po_rows = [["PO / Number", "Equipment", "Supplier", "Status / Notes"]]
    for v in cert["affected_violated_commitments"]:
        po_rows.append(
            [
                f"{v['po_id']} ({v['po_number']})",
                v["equipment_id"],
                v["supplier"][:28],
                f"VIOLATED: {', '.join(v['failed_requirements'])}",
            ]
        )
    for p in cert["preserved_compliant_commitments"]:
        po_rows.append(
            [
                f"{p['po_id']} ({p['po_number']})",
                p["equipment_id"],
                p["supplier"][:28],
                "SATISFIED (Preserved — No Rework)",
            ]
        )
    for u in cert["unresolved_commitments"]:
        po_rows.append(
            [
                f"{u['po_id']} ({u['po_number']})",
                u["equipment_id"],
                "See RFI",
                f"UNRESOLVED: {('; '.join(u['reasons']))[:85]}",
            ]
        )
    t_po = Table(po_rows, colWidths=[98, 72, 128, 229])
    t_po.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#34566A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 7.8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D6D4CC")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story.append(t_po)

    # 3. RFIs & Admin Revalidation
    story.append(Paragraph("3. Targeted RFIs & Administrative Revalidation Conditions", h2))
    if cert["rfi_drafts"]:
        for rfi in cert["rfi_drafts"]:
            story.append(
                Paragraph(
                    f"• <b>{rfi['rfi_id']}</b> [{rfi['affected_record_id']}]: {rfi['question']} "
                    f"<i>(Required: {rfi['required_evidence']})</i>",
                    body,
                )
            )
    else:
        story.append(Paragraph("No open technical RFIs.", body))
    if cert["administrative_revalidation_items"]:
        reval_str = ", ".join(
            f"{r['po_id']}/{r['submittal_id']} ({r['compliance_state']})"
            for r in cert["administrative_revalidation_items"]
        )
        story.append(Paragraph(f"<b>Administrative Submittal Revalidation Required:</b> {reval_str}", body))

    # 4. Recovery Optimization & Financial Assumptions
    sr = cert["schedule_and_recovery"]
    fa = sr["financial_assumptions"]
    story.append(Paragraph("4. Recovery Optimization, Schedule & Financial Assumptions", h2))
    story.append(
        Paragraph(
            f"<b>Solver Status:</b> {sr['recovery_status']} | <b>Readiness:</b> {sr['readiness_status']} | "
            f"<b>Baseline Finish:</b> Day {sr['baseline_completion_day']} | "
            f"<b>Budget Cap:</b> {format_usd(fa['budget_cap_cents'])} | "
            f"<b>Delay Penalty:</b> {format_usd(fa['daily_delay_cost_cents'])}/day",
            body,
        )
    )
    all_plans = ([sr["recommended_plan"]] if sr["recommended_plan"] else []) + sr["alternative_pareto_plans"]
    if all_plans:
        pl_rows = [["Plan", "Actions", "Direct+Disrupt.", "Delay", "Total Impact", "Checks"]]
        for pl in all_plans:
            tag = f"{pl['plan_id']} (REC)" if pl["is_recommended"] else pl["plan_id"]
            pl_rows.append(
                [
                    tag,
                    " + ".join(pl["actions"])[:78],
                    f"${pl['direct_plus_disruption_usd']:,.2f}",
                    f"+{pl['delay_days']}d (D{pl['completion_day']})",
                    f"${pl['total_impact_usd']:,.2f}",
                    "PASS" if all(pl["constraint_checks"].values()) else "FAIL",
                ]
            )
        t_pl = Table(pl_rows, colWidths=[68, 195, 76, 68, 76, 44])
        t_pl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#28745B")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 7.6),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D6D4CC")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(Spacer(1, 4))
        story.append(t_pl)

    if sr["rejected_options"]:
        rej_str = "; ".join(
            f"{r['action_id']} ({', '.join(r['violated_constraints'])})" for r in sr["rejected_options"]
        )
        story.append(Spacer(1, 4))
        story.append(Paragraph(f"<b>Rejected Candidate Options:</b> {rej_str}", body))

    # 5. Document Hashes & Limitations
    story.append(Paragraph("5. Source Document SHA-256 Registry & Known Limitations", h2))
    doc_rows = [["Filename", "Type", "Version", "SHA-256 Digest"]]
    for d in cert["documents"]:
        doc_rows.append([d["filename"], d["type"], d["version"], d["sha256"][:36] + "..."])
    t_doc = Table(doc_rows, colWidths=[145, 95, 55, 232])
    t_doc.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EDEAE2")),
                ("FONTSIZE", (0, 0), (-1, -1), 7.4),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D6D4CC")),
            ]
        )
    )
    story.append(t_doc)
    story.append(Spacer(1, 6))
    story.append(
        Paragraph(
            "<b>Limitations:</b> " + " ".join(cert["known_limitations"]) + " | "
            f"<b>External API Cost:</b> ${cert['execution_metadata']['external_api_cost_usd']:.2f}",
            body,
        )
    )

    doc.build(story)
    return buf.getvalue()


def save_certificate_files(bundle: ProjectBundle, job: JobRecord, out_dir: Path) -> tuple[Path, Path]:
    """Write both JSON and PDF Decision Certificate files to disk."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cert_json = build_decision_certificate_json(bundle, job)
    json_path = out_dir / f"{bundle.project_id}_decision_certificate.json"
    pdf_path = out_dir / f"{bundle.project_id}_decision_certificate.pdf"
    import json

    json_path.write_text(json.dumps(cert_json, indent=2), encoding="utf-8")
    pdf_path.write_bytes(render_decision_certificate_pdf(cert_json))
    return pdf_path, json_path
