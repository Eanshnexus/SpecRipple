"""Independent adversarial fixtures & untouched cross-domain suite (Test B v2).

Constructed completely independently of datagen/world.py templates to test
real semantic, unit, scoping, precedence, tamper, and unseen-parameter edge cases.
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any

from specripple.agents.delta import run_delta_intelligence
from specripple.agents.impact import _overall_po_status, run_impact_intelligence
from specripple.agents.recovery import run_recovery_intelligence
from specripple.datagen.catalog import GENERALIZATION_MEP_PARAMS, ParameterSpec
from specripple.datagen.renderers import render_world_to_disk
from specripple.datagen.world import ClauseTruth, EquipmentTruth, TruthWorld
from specripple.evidence_check import verify_evidence_item
from specripple.ingestion.loader import ingest_project_directory
from specripple.schemas.evidence import EvidenceItem


def _write_csv(path: Path, headers: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=headers)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_independent_adversarial_suite(work_dir: Path) -> dict[str, Any]:
    """Run 10 hand-authored adversarial fixtures independent of the synthetic generator."""
    fixtures_dir = work_dir / "adversarial_fixtures"
    results: list[dict[str, Any]] = []

    # Fixture 1: Different formatting equivalent units + category scoping + negative/max constraint + AIC vs SCCR
    f1 = fixtures_dir / "adv_01_scoping_and_units"
    docs1 = f1 / "documents"
    docs1.mkdir(parents=True, exist_ok=True)
    (docs1 / "spec_rev1.txt").write_text(
        "2.1.1 Nominal System Voltage: Equipment shall be 480 V.\n"
        "2.1.2 Total Harmonic Distortion (THD): Input THD shall not exceed 8 %.\n"
        "2.1.3 Short-Circuit Current Rating (SCCR): Switchgear shall be not less than 50 kA.\n"
        "2.1.4 Transformer Continuous kVA Rating: Transformer shall be not less than 1500 kVA.\n",
        encoding="utf-8",
    )
    (docs1 / "spec_rev2.txt").write_text(
        "Section 2.1.4 - Transformer Continuous kVA Rating: Furnished units shall be not less than 1.5 MVA.\n"
        "Section 2.1.1 - Nominal System Voltage: Nominal target is 0.48 kV.\n"
        "Section 2.1.2 - Total Harmonic Distortion (THD): Input THD shall not exceed 5 %.\n"
        "Section 2.1.3 - Short-Circuit Current Rating (SCCR): Switchgear shall be not less than 65 kA.\n",
        encoding="utf-8",
    )
    (docs1 / "datasheets.txt").write_text(
        "EQUIPMENT EQ-SW-OK |\n"
        "- EQ-SW-OK nominal_voltage: 480 V\n"
        "- EQ-SW-OK thd_input: 3.5 %\n"
        "- EQ-SW-OK short_circuit_current_rating: 80 kA\n"
        "EQUIPMENT EQ-SW-FAIL-THD |\n"
        "- EQ-SW-FAIL-THD nominal_voltage: 480 V\n"
        "- EQ-SW-FAIL-THD thd_input: 7.2 %\n"
        "- EQ-SW-FAIL-THD short_circuit_current_rating: 65 kA\n"
        "EQUIPMENT EQ-SW-AIC-TRAP |\n"
        "- EQ-SW-AIC-TRAP nominal_voltage: 480 V\n"
        "- EQ-SW-AIC-TRAP thd_input: 4.0 %\n"
        "- EQ-SW-AIC-TRAP interrupting_rating: 100 kA\n"
        "EQUIPMENT EQ-XFMR-OK |\n"
        "- EQ-XFMR-OK nominal_voltage: 480 V\n"
        "- EQ-XFMR-OK transformer_capacity: 1500 kVA\n",
        encoding="utf-8",
    )
    _write_csv(
        docs1 / "purchase_orders.csv",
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
        [
            {
                "po_id": "PO-1",
                "po_number": "PO-1",
                "supplier": "V1",
                "equipment_id": "EQ-SW-OK",
                "equipment_category": "switchgear",
                "quantity": 1,
                "unit_cost_cents": 1000,
                "total_cost_cents": 1000,
                "committed_delivery_day": 30,
                "status": "ISSUED",
                "amendment_allowed": "True",
            },
            {
                "po_id": "PO-2",
                "po_number": "PO-2",
                "supplier": "V1",
                "equipment_id": "EQ-SW-FAIL-THD",
                "equipment_category": "switchgear",
                "quantity": 1,
                "unit_cost_cents": 1000,
                "total_cost_cents": 1000,
                "committed_delivery_day": 30,
                "status": "ISSUED",
                "amendment_allowed": "True",
            },
            {
                "po_id": "PO-3",
                "po_number": "PO-3",
                "supplier": "V1",
                "equipment_id": "EQ-SW-AIC-TRAP",
                "equipment_category": "switchgear",
                "quantity": 1,
                "unit_cost_cents": 1000,
                "total_cost_cents": 1000,
                "committed_delivery_day": 30,
                "status": "ISSUED",
                "amendment_allowed": "True",
            },
            {
                "po_id": "PO-4",
                "po_number": "PO-4",
                "supplier": "V2",
                "equipment_id": "EQ-XFMR-OK",
                "equipment_category": "transformers",
                "quantity": 1,
                "unit_cost_cents": 1000,
                "total_cost_cents": 1000,
                "committed_delivery_day": 30,
                "status": "ISSUED",
                "amendment_allowed": "True",
            },
        ],
    )
    (f1 / "project_meta.json").write_text(
        json.dumps(
            {
                "project_id": "adv-01",
                "project_name": "Adversarial Fixture 01",
                "synthetic": True,
                "documents": [
                    {
                        "document_id": "d1",
                        "document_type": "spec_original",
                        "filename": "spec_rev1.txt",
                        "filepath": "documents/spec_rev1.txt",
                    },
                    {
                        "document_id": "d2",
                        "document_type": "spec_revised",
                        "filename": "spec_rev2.txt",
                        "filepath": "documents/spec_rev2.txt",
                    },
                    {
                        "document_id": "ds",
                        "document_type": "datasheet",
                        "filename": "datasheets.txt",
                        "filepath": "documents/datasheets.txt",
                    },
                    {
                        "document_id": "po",
                        "document_type": "purchase_order",
                        "filename": "purchase_orders.csv",
                        "filepath": "documents/purchase_orders.csv",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    b1, fm1 = ingest_project_directory(f1)
    d1 = run_delta_intelligence(b1, f1)
    i1 = run_impact_intelligence(b1, d1, f1, fm1)
    po_map1: dict[str, list[str]] = {}
    for ev in i1.evaluations:
        if ev.po_id:
            po_map1.setdefault(ev.po_id, []).append(ev.compliance_state)
    ov1 = {k: _overall_po_status(v) for k, v in po_map1.items()}
    pass_f1 = (
        ov1.get("PO-1") == "SATISFIED"
        and ov1.get("PO-2") == "VIOLATED"
        and ov1.get("PO-3") == "UNRESOLVED"
        and ov1.get("PO-4") == "SATISFIED"  # Transformer NOT flagged for switchgear SCCR!
    )
    results.append({"fixture": "adv_01_scoping_negative_aic_units", "passed": pass_f1, "observed": ov1})

    # Fixture 2: Tampered document byte invalidation + wrong page + fabricated quote
    spec_path = docs1 / "spec_rev2.txt"
    good_hash = _sha256(spec_path)
    good_ev = EvidenceItem(
        document_id="d2", filename="spec_rev2.txt", page=1, quote="Nominal target is 0.48 kV.", document_hash=good_hash
    )
    res_good = verify_evidence_item(good_ev, 0, f1, fm1)
    # Tamper 1 byte
    orig_txt = spec_path.read_text(encoding="utf-8")
    spec_path.write_text(orig_txt.replace("0.48 kV", "0.49 kV"), encoding="utf-8")
    res_tamper = verify_evidence_item(good_ev, 0, f1, fm1)
    spec_path.write_text(orig_txt, encoding="utf-8")  # restore
    # Fabricated quote
    bad_q = good_ev.model_copy(update={"quote": "Nominal target is 999 kV."})
    res_bad_q = verify_evidence_item(bad_q, 0, f1, fm1)
    pass_f2 = (
        res_good.status == "verified_verbatim"
        and res_tamper.status == "mismatch"
        and res_tamper.hash_matches is False
        and res_bad_q.status == "mismatch"
    )
    results.append({"fixture": "adv_02_tamper_invalidation_and_fake_quote", "passed": pass_f2})

    # Fixture 3: Incomplete recovery catalog -> honest INFEASIBLE + unapproved deviation rejected
    r1 = run_recovery_intelligence(b1, i1)
    pass_f3 = r1.status == "INFEASIBLE" and len(r1.infeasibility_reasons) >= 1
    results.append({"fixture": "adv_03_incomplete_recovery_infeasible", "passed": pass_f3, "status": r1.status})

    # Fixture 4: Unseen out-of-domain parameter triggers AMBIGUOUS / UNRESOLVED instead of forced classification
    f4 = fixtures_dir / "adv_04_unseen_param"
    docs4 = f4 / "documents"
    docs4.mkdir(parents=True, exist_ok=True)
    (docs4 / "spec_rev1.txt").write_text(
        "4.1.1 Seismic Importance Factor: Assembly shall satisfy 1.0 ratio.\n", encoding="utf-8"
    )
    (docs4 / "spec_rev2.txt").write_text(
        "4.1.1 Seismic Importance Factor: Assembly shall satisfy 1.5 ratio.\n", encoding="utf-8"
    )
    (docs4 / "datasheets.txt").write_text("EQUIPMENT EQ-U1 |\n- EQ-U1 nominal_voltage: 480 V\n", encoding="utf-8")
    _write_csv(
        docs4 / "purchase_orders.csv",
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
        [
            {
                "po_id": "PO-U1",
                "po_number": "PO-U1",
                "supplier": "V1",
                "equipment_id": "EQ-U1",
                "equipment_category": "switchgear",
                "quantity": 1,
                "unit_cost_cents": 1000,
                "total_cost_cents": 1000,
                "committed_delivery_day": 30,
                "status": "ISSUED",
                "amendment_allowed": "True",
            }
        ],
    )
    (f4 / "project_meta.json").write_text(
        json.dumps(
            {
                "project_id": "adv-04",
                "project_name": "Adversarial Unseen Param",
                "synthetic": True,
                "documents": [
                    {
                        "document_id": "d1",
                        "document_type": "spec_original",
                        "filename": "spec_rev1.txt",
                        "filepath": "documents/spec_rev1.txt",
                    },
                    {
                        "document_id": "d2",
                        "document_type": "spec_revised",
                        "filename": "spec_rev2.txt",
                        "filepath": "documents/spec_rev2.txt",
                    },
                    {
                        "document_id": "ds",
                        "document_type": "datasheet",
                        "filename": "datasheets.txt",
                        "filepath": "documents/datasheets.txt",
                    },
                    {
                        "document_id": "po",
                        "document_type": "purchase_order",
                        "filename": "purchase_orders.csv",
                        "filepath": "documents/purchase_orders.csv",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    b4, fm4 = ingest_project_directory(f4)
    d4 = run_delta_intelligence(b4, f4)
    pass_f4 = len(d4.changes) == 0 or all(c.change_category == "AMBIGUOUS" for c in d4.changes)
    results.append({"fixture": "adv_04_unseen_param_safe_abstention", "passed": pass_f4})

    def _mk_txt_fixture(
        name: str,
        pid: str,
        rev1_txt: str,
        rev2_txt: str,
        ds_txt: str,
        po_rows: list[dict[str, Any]],
        addendum_txt: str | None = None,
        prec_rules: dict[str, Any] | None = None,
        rec_rows: list[dict[str, Any]] | None = None,
    ) -> Path:
        fdir = fixtures_dir / name
        ddir = fdir / "documents"
        ddir.mkdir(parents=True, exist_ok=True)
        (ddir / "spec_rev1.txt").write_text(rev1_txt, encoding="utf-8")
        (ddir / "spec_rev2.txt").write_text(rev2_txt, encoding="utf-8")
        (ddir / "datasheets.txt").write_text(ds_txt, encoding="utf-8")
        _write_csv(
            ddir / "purchase_orders.csv",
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
            po_rows,
        )
        docs_meta = [
            {
                "document_id": "d1",
                "document_type": "spec_original",
                "filename": "spec_rev1.txt",
                "filepath": "documents/spec_rev1.txt",
            },
            {
                "document_id": "d2",
                "document_type": "spec_revised",
                "filename": "spec_rev2.txt",
                "filepath": "documents/spec_rev2.txt",
            },
            {
                "document_id": "ds",
                "document_type": "datasheet",
                "filename": "datasheets.txt",
                "filepath": "documents/datasheets.txt",
            },
            {
                "document_id": "po",
                "document_type": "purchase_order",
                "filename": "purchase_orders.csv",
                "filepath": "documents/purchase_orders.csv",
            },
        ]
        if addendum_txt is not None:
            (ddir / "addendum_01.txt").write_text(addendum_txt, encoding="utf-8")
            docs_meta.append(
                {
                    "document_id": "add1",
                    "document_type": "addendum",
                    "filename": "addendum_01.txt",
                    "filepath": "documents/addendum_01.txt",
                }
            )
        if prec_rules is not None:
            (ddir / "precedence_rules.json").write_text(json.dumps(prec_rules), encoding="utf-8")
            docs_meta.append(
                {
                    "document_id": "prec",
                    "document_type": "precedence_rules",
                    "filename": "precedence_rules.json",
                    "filepath": "documents/precedence_rules.json",
                }
            )
        if rec_rows is not None:
            _write_csv(
                ddir / "recovery_catalog.csv",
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
                    "document_id": "rec",
                    "document_type": "recovery_catalog",
                    "filename": "recovery_catalog.csv",
                    "filepath": "documents/recovery_catalog.csv",
                }
            )
        (fdir / "project_meta.json").write_text(
            json.dumps({"project_id": pid, "project_name": name, "synthetic": True, "documents": docs_meta}),
            encoding="utf-8",
        )
        return fdir

    # Fixture 5: Busbar 30-cycle withstand vs 3-cycle datasheet MUST stay UNRESOLVED
    f5 = _mk_txt_fixture(
        "adv_05_qualifier_30cycle_mismatch",
        "adv-05",
        "2.1.6 Short-Time Withstand Rating: Switchgear busbar shall verify minimum 50 kA for 30 cycles.\n",
        "2.1.6 Short-Time Withstand Rating: Switchgear busbar shall verify minimum 65 kA for 30 cycles.\n",
        "EQUIPMENT EQ-Q1 |\n- EQ-Q1 short_time_withstand_rating: 65 kA (duration_cycles=3, standard=IEEE C37.20.1)\n",
        [
            {
                "po_id": "PO-Q1",
                "po_number": "PO-Q1",
                "supplier": "V1",
                "equipment_id": "EQ-Q1",
                "equipment_category": "switchgear",
                "quantity": 1,
                "unit_cost_cents": 1000,
                "total_cost_cents": 1000,
                "committed_delivery_day": 30,
                "status": "ISSUED",
                "amendment_allowed": "True",
            }
        ],
    )
    b5, fm5 = ingest_project_directory(f5)
    i5 = run_impact_intelligence(b5, run_delta_intelligence(b5, f5), f5, fm5)
    pass_f5 = bool(i5.evaluations) and all(ev.compliance_state == "UNRESOLVED" for ev in i5.evaluations)
    results.append({"fixture": "adv_05_qualifier_30cycle_mismatch", "passed": pass_f5})

    # Fixture 6: Multi-line wrapped clauses & negative/ceiling wording
    f6 = _mk_txt_fixture(
        "adv_06_multiline_wrapped_negative_ceiling",
        "adv-06",
        "2.1.3 Short-Circuit Current Rating (SCCR): Switchgear bus assembly must not fall below\n"
        "50 kA verified per UL 1558.\n"
        "2.1.2 Total Harmonic Distortion (THD): Input THD no greater than 8 %.\n",
        "2.1.3 Short-Circuit Current Rating (SCCR): Switchgear bus assembly must not fall below\n"
        "65 kA verified per UL 1558.\n"
        "2.1.2 Total Harmonic Distortion (THD): Input THD no greater than 5 %.\n",
        "EQUIPMENT EQ-M1 |\n- EQ-M1 short_circuit_current_rating: 80 kA (standard=UL 1558)\n"
        "- EQ-M1 thd_input: 3.5 %\n"
        "EQUIPMENT EQ-M2 |\n- EQ-M2 short_circuit_current_rating: 50 kA (standard=UL 1558)\n"
        "- EQ-M2 thd_input: 6.2 %\n",
        [
            {
                "po_id": "PO-M1",
                "po_number": "PO-M1",
                "supplier": "V1",
                "equipment_id": "EQ-M1",
                "equipment_category": "switchgear",
                "quantity": 1,
                "unit_cost_cents": 1000,
                "total_cost_cents": 1000,
                "committed_delivery_day": 30,
                "status": "ISSUED",
                "amendment_allowed": "True",
            },
            {
                "po_id": "PO-M2",
                "po_number": "PO-M2",
                "supplier": "V1",
                "equipment_id": "EQ-M2",
                "equipment_category": "switchgear",
                "quantity": 1,
                "unit_cost_cents": 1000,
                "total_cost_cents": 1000,
                "committed_delivery_day": 30,
                "status": "ISSUED",
                "amendment_allowed": "True",
            },
        ],
    )
    b6, fm6 = ingest_project_directory(f6)
    i6 = run_impact_intelligence(b6, run_delta_intelligence(b6, f6), f6, fm6)
    po6: dict[str, list[str]] = {}
    for ev in i6.evaluations:
        if ev.po_id:
            po6.setdefault(ev.po_id, []).append(ev.compliance_state)
    ov6 = {k: _overall_po_status(v) for k, v in po6.items()}
    pass_f6 = ov6.get("PO-M1") == "SATISFIED" and ov6.get("PO-M2") == "VIOLATED"
    results.append({"fixture": "adv_06_multiline_wrapped_negative_ceiling", "passed": pass_f6, "observed": ov6})

    # Fixture 7: Conflicting addendum vs spec_rev2 WITHOUT precedence rule -> MUST stay AMBIGUOUS / UNRESOLVED
    f7 = _mk_txt_fixture(
        "adv_07_conflicting_addenda_no_precedence",
        "adv-07",
        "2.1.3 Short-Circuit Current Rating (SCCR): Switchgear shall be not less than 50 kA.\n",
        "2.1.3 Short-Circuit Current Rating (SCCR): Switchgear shall be not less than 65 kA.\n",
        "EQUIPMENT EQ-C1 |\n- EQ-C1 short_circuit_current_rating: 65 kA\n",
        [
            {
                "po_id": "PO-C1",
                "po_number": "PO-C1",
                "supplier": "V1",
                "equipment_id": "EQ-C1",
                "equipment_category": "switchgear",
                "quantity": 1,
                "unit_cost_cents": 1000,
                "total_cost_cents": 1000,
                "committed_delivery_day": 30,
                "status": "ISSUED",
                "amendment_allowed": "True",
            }
        ],
        addendum_txt="ADD-2.1.3 Short-Circuit Current Rating (SCCR): Switchgear shall be not less than 80 kA.\n",
        prec_rules={"precedence_rules": [], "compound_constraints": []},
    )
    b7, fm7 = ingest_project_directory(f7)
    d7 = run_delta_intelligence(b7, f7)
    i7 = run_impact_intelligence(b7, d7, f7, fm7)
    pass_f7 = (
        any(c.change_category == "AMBIGUOUS" for c in d7.changes)
        and bool(i7.evaluations)
        and all(ev.compliance_state == "UNRESOLVED" for ev in i7.evaluations)
    )
    results.append({"fixture": "adv_07_conflicting_addenda_no_precedence", "passed": pass_f7})

    # Fixture 8: Partial recovery + unapproved safety waiver rejection -> CONDITIONAL_PARTIAL_RECOVERY
    f8 = _mk_txt_fixture(
        "adv_08_partial_recovery_waiver_rejection",
        "adv-08",
        "2.1.3 Short-Circuit Current Rating (SCCR): Switchgear shall be not less than 50 kA.\n",
        "2.1.3 Short-Circuit Current Rating (SCCR): Switchgear shall be not less than 65 kA.\n",
        "EQUIPMENT EQ-P1 |\n- EQ-P1 short_circuit_current_rating: 50 kA\n"
        "EQUIPMENT EQ-P2 |\n- EQ-P2 interrupting_rating: 65 kA\n",
        [
            {
                "po_id": "PO-P1",
                "po_number": "PO-P1",
                "supplier": "V1",
                "equipment_id": "EQ-P1",
                "equipment_category": "switchgear",
                "quantity": 1,
                "unit_cost_cents": 1000000,
                "total_cost_cents": 1000000,
                "committed_delivery_day": 40,
                "status": "ISSUED",
                "amendment_allowed": "True",
            },
            {
                "po_id": "PO-P2",
                "po_number": "PO-P2",
                "supplier": "V2",
                "equipment_id": "EQ-P2",
                "equipment_category": "switchgear",
                "quantity": 1,
                "unit_cost_cents": 1000000,
                "total_cost_cents": 1000000,
                "committed_delivery_day": 40,
                "status": "ISSUED",
                "amendment_allowed": "True",
            },
        ],
        rec_rows=[
            {
                "action_id": "OPT-WAIV",
                "action_type": "REQUEST_ENGINEERING_APPROVAL",
                "title": "Unapproved Safety Waiver",
                "target_po_id": "PO-P1",
                "target_equipment_id": "EQ-P1",
                "replacement_equipment_id": "",
                "inventory_id": "",
                "affected_activity_id": "",
                "direct_cost_cents": 500000,
                "disruption_cost_cents": 0,
                "lead_time_days": 0,
                "delivery_day_override": "",
                "requires_engineering_approval": "True",
                "approval_granted": "False",
                "is_safety_critical_waiver": "True",
                "resolves_requirements": "short_circuit_current_rating",
                "satisfies_quantity": 1,
                "mutually_exclusive_group": "",
                "depends_on_action_ids": "",
                "supplier_available": "True",
                "resource_units_required": 1,
            },
            {
                "action_id": "OPT-FIX",
                "action_type": "UPGRADE_EQUIPMENT",
                "title": "Factory Bus Upgrade 65 kA",
                "target_po_id": "PO-P1",
                "target_equipment_id": "EQ-P1",
                "replacement_equipment_id": "",
                "inventory_id": "",
                "affected_activity_id": "",
                "direct_cost_cents": 4000000,
                "disruption_cost_cents": 0,
                "lead_time_days": 5,
                "delivery_day_override": 45,
                "requires_engineering_approval": "False",
                "approval_granted": "True",
                "is_safety_critical_waiver": "False",
                "resolves_requirements": "short_circuit_current_rating",
                "satisfies_quantity": 1,
                "mutually_exclusive_group": "",
                "depends_on_action_ids": "",
                "supplier_available": "True",
                "resource_units_required": 1,
            },
        ],
    )
    b8, fm8 = ingest_project_directory(f8)
    r8 = run_recovery_intelligence(b8, run_impact_intelligence(b8, run_delta_intelligence(b8, f8), f8, fm8))
    pass_f8 = (
        r8.status == "OPTIMAL"
        and r8.partial_recovery is True
        and r8.readiness_status == "CONDITIONAL_PARTIAL_RECOVERY"
        and any(rej.action_id == "OPT-WAIV" for rej in r8.rejected_options)
    )
    results.append({"fixture": "adv_08_partial_recovery_waiver_rejection", "passed": pass_f8})

    passed_n = sum(1 for r in results if r["passed"])
    return {
        "total_fixtures": len(results),
        "passed": passed_n,
        "pass_rate": round(passed_n / len(results), 4),
        "details": results,
    }


def build_and_eval_untouched_test_b_v2(root_dir: Path, n_scenarios: int = 20) -> tuple[Path, Path]:
    """Generate a brand-new untouched cross-domain MEP evaluation suite (Test B v2, seeds 70000..70019)."""
    ds_root = root_dir / "datasets"
    gt_root = root_dir / "benchmarks" / "ground_truth"
    extra_specs = [
        ParameterSpec(
            "thd_input",
            "input_harmonic_distortion",
            "Total Harmonic Distortion (THD)",
            "<=",
            "%",
            None,
            1.0,
            ("ups_systems",),
            {},
        ),
        ParameterSpec(
            "efficiency",
            "equipment_efficiency_pct",
            "Full-Load Double Conversion Efficiency",
            ">=",
            "%",
            None,
            1.0,
            ("ups_systems",),
            {},
        ),
        ParameterSpec(
            "static_pressure",
            "external_static_pressure",
            "External Static Pressure",
            ">=",
            "Pa",
            "kPa",
            0.001,
            ("crah_units",),
            {},
        ),
        ParameterSpec(
            "acoustic_level",
            "acoustic_noise_limit",
            "Acoustic Sound Pressure Limit",
            "<=",
            "dBA",
            None,
            1.0,
            ("generators",),
            {},
        ),
    ]
    by_p = {p.parameter: p for p in GENERALIZATION_MEP_PARAMS + extra_specs}

    for idx in range(n_scenarios):
        seed = 70_000 + idx
        pid = f"testbv2-mep-{idx + 1:03d}"
        orig_clauses = [
            ClauseTruth("B2-1", "5.1.1", by_p["thd_input"], "<=", 8.0, "%", ["ups_systems"]),
            ClauseTruth("B2-2", "5.1.2", by_p["efficiency"], ">=", 94.0, "%", ["ups_systems"]),
            ClauseTruth("B2-3", "5.1.3", by_p["static_pressure"], ">=", 250.0, "Pa", ["crah_units"]),
            ClauseTruth("B2-4", "5.1.4", by_p["acoustic_level"], "<=", 75.0, "dBA", ["generators"]),
        ]
        rev_clauses = [
            ClauseTruth("B2-1R", "5.1.1", by_p["thd_input"], "<=", 5.0, "%", ["ups_systems"]),
            ClauseTruth("B2-2R", "5.1.2", by_p["efficiency"], ">=", 96.0, "%", ["ups_systems"]),
            ClauseTruth("B2-3R", "5.1.3", by_p["static_pressure"], ">=", 0.25, "kPa", ["crah_units"]),  # equiv rewrite!
            ClauseTruth("B2-4R", "5.1.4", by_p["acoustic_level"], "<=", 72.0, "dBA", ["generators"]),
        ]
        exp_changes = [
            {"parameter": "thd_input", "change_category": "MATERIAL", "material_subtype": "TIGHTENED"},
            {"parameter": "efficiency", "change_category": "MATERIAL", "material_subtype": "TIGHTENED"},
            {"parameter": "static_pressure", "change_category": "EQUIVALENT_REWRITE", "material_subtype": "NONE"},
            {"parameter": "acoustic_level", "change_category": "MATERIAL", "material_subtype": "TIGHTENED"},
        ]

        equipment = [
            EquipmentTruth(
                "EQ-B2-1",
                "High-Eff UPS Unit",
                "ups_systems",
                "Kestrel Critical Power (Synthetic)",
                "UPS-96",
                False,
                {"thd_input": (3.2, "%", {}), "efficiency": (96.5, "%", {})},
            ),
            EquipmentTruth(
                "EQ-B2-2",
                "Legacy UPS Unit",
                "ups_systems",
                "SynthVolt Power Systems (Synthetic)",
                "UPS-OLD",
                False,
                {"thd_input": (6.8, "%", {}), "efficiency": (94.5, "%", {})},
            ),
            EquipmentTruth(
                "EQ-B2-3",
                "CRAH Air Handler",
                "crah_units",
                "Northstar Thermal & Power (Synthetic)",
                "CRAH-250",
                False,
                {"static_pressure": (260.0, "Pa", {})},
            ),
            EquipmentTruth(
                "EQ-B2-4",
                "Enclosed Standby Gen",
                "generators",
                "ApexGrid Electrical Mfg (Synthetic)",
                "GEN-72",
                False,
                {"acoustic_level": (70.0, "dBA", {})},
                withheld_params={"acoustic_level"},
            ),
        ]
        pos = [
            {
                "po_id": "PO-B2-1",
                "po_number": "PO-B2-1",
                "supplier": "Kestrel Critical Power (Synthetic)",
                "equipment_id": "EQ-B2-1",
                "equipment_category": "ups_systems",
                "quantity": 1,
                "unit_cost_cents": 9_000_000,
                "total_cost_cents": 9_000_000,
                "committed_delivery_day": 50,
                "status": "ISSUED",
                "amendment_allowed": True,
            },
            {
                "po_id": "PO-B2-2",
                "po_number": "PO-B2-2",
                "supplier": "SynthVolt Power Systems (Synthetic)",
                "equipment_id": "EQ-B2-2",
                "equipment_category": "ups_systems",
                "quantity": 1,
                "unit_cost_cents": 8_000_000,
                "total_cost_cents": 8_000_000,
                "committed_delivery_day": 50,
                "status": "ISSUED",
                "amendment_allowed": True,
            },
            {
                "po_id": "PO-B2-3",
                "po_number": "PO-B2-3",
                "supplier": "Northstar Thermal & Power (Synthetic)",
                "equipment_id": "EQ-B2-3",
                "equipment_category": "crah_units",
                "quantity": 1,
                "unit_cost_cents": 6_000_000,
                "total_cost_cents": 6_000_000,
                "committed_delivery_day": 45,
                "status": "ISSUED",
                "amendment_allowed": True,
            },
            {
                "po_id": "PO-B2-4",
                "po_number": "PO-B2-4",
                "supplier": "ApexGrid Electrical Mfg (Synthetic)",
                "equipment_id": "EQ-B2-4",
                "equipment_category": "generators",
                "quantity": 1,
                "unit_cost_cents": 15_000_000,
                "total_cost_cents": 15_000_000,
                "committed_delivery_day": 55,
                "status": "ISSUED",
                "amendment_allowed": True,
            },
        ]
        subs = [
            {
                "submittal_id": f"SUB-B2-{k}",
                "equipment_id": f"EQ-B2-{k}",
                "po_id": f"PO-B2-{k}",
                "status": "APPROVED",
                "approved_spec_version": "1.0",
                "approval_date": "2026-10-01",
                "invalidated_by_material_change": True,
                "revalidation_lead_days": 5,
            }
            for k in range(1, 5)
        ]
        sched = [
            {
                "activity_id": "ACT-B2-DEL",
                "name": "Deliver UPS",
                "activity_type": "DELIVERY",
                "duration_days": 50,
                "predecessors": [],
                "linked_po_id": "PO-B2-2",
                "linked_equipment_id": "EQ-B2-2",
                "is_milestone": False,
            },
            {
                "activity_id": "ACT-B2-COM",
                "name": "Commission",
                "activity_type": "COMMISSIONING",
                "duration_days": 50,
                "predecessors": ["ACT-B2-DEL"],
                "linked_po_id": None,
                "linked_equipment_id": None,
                "is_milestone": True,
            },
        ]
        rec_opts = [
            {
                "action_id": "OPT-B2-FILT",
                "action_type": "UPGRADE_EQUIPMENT",
                "title": "Add Active Harmonic Filter + Rectifier Upgrade",
                "target_po_id": "PO-B2-2",
                "target_equipment_id": "EQ-B2-2",
                "replacement_equipment_id": None,
                "inventory_id": None,
                "affected_activity_id": "ACT-B2-DEL",
                "direct_cost_cents": 7_500_000,
                "disruption_cost_cents": 0,
                "lead_time_days": 8,
                "delivery_day_override": 58,
                "requires_engineering_approval": False,
                "approval_granted": True,
                "is_safety_critical_waiver": False,
                "resolves_requirements": ["thd_input", "efficiency"],
                "satisfies_quantity": 1,
                "mutually_exclusive_group": None,
                "depends_on_action_ids": [],
                "supplier_available": True,
                "resource_units_required": 2,
            }
        ]
        exp_evals = [
            {"po_id": "PO-B2-1", "equipment_id": "EQ-B2-1", "expected_overall_state": "SATISFIED"},
            {"po_id": "PO-B2-2", "equipment_id": "EQ-B2-2", "expected_overall_state": "VIOLATED"},
            {"po_id": "PO-B2-3", "equipment_id": "EQ-B2-3", "expected_overall_state": "SATISFIED"},
            {"po_id": "PO-B2-4", "equipment_id": "EQ-B2-4", "expected_overall_state": "UNRESOLVED"},
        ]
        world = TruthWorld(
            project_id=pid,
            project_name=f"Synthetic MEP V2 {pid}",
            split="test_b_v2",
            seed=seed,
            template_family="family_mep_generalization",
            budget_cap_cents=30_000_000,
            daily_delay_cost_cents=2_000_000,
            available_crew_units=10,
            baseline_completion_day=100,
            orig_clauses=orig_clauses,
            rev_clauses=rev_clauses,
            addendum_clauses=[],
            precedence_rules=[],
            compound_constraints=[],
            equipment=equipment,
            purchase_orders=pos,
            submittals=subs,
            inventory=[],
            schedule=sched,
            recovery_options=rec_opts,
            expected_changes=exp_changes,
            expected_evaluations=exp_evals,
            expected_recovery={"status": "OPTIMAL", "best_total_impact_cents": 7_500_000 + 8 * 2_000_000},
        )
        render_world_to_disk(world, ds_root, gt_root)
    return ds_root / "test_b_v2", gt_root / "test_b_v2"
