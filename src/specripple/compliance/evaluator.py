"""Deterministic requirement-to-equipment compliance evaluator.

Enforces 3-state compliance: SATISFIED, VIOLATED, UNRESOLVED.
Never conflates distinct physical rating semantics (e.g. AIC vs SCCR).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from specripple.extraction.units import (
    NEMA_COMPATIBILITY,
    check_qualifiers_compatible,
    evaluate_numeric_operator,
    normalize_quantity,
)
from specripple.schemas.evidence import EvidenceItem
from specripple.schemas.procurement import EquipmentAttribute, EquipmentRecord
from specripple.schemas.requirements import TechnicalRequirement


@dataclass
class ComplianceEvalResult:
    """Result of evaluating one requirement against one equipment record."""

    state: Literal["SATISFIED", "VIOLATED", "UNRESOLVED"]
    observed_value: float | str | bool | None
    observed_unit: str | None
    evidence_conflict: bool
    conflict_details: str | None
    evidence: list[EvidenceItem]
    reasoning_trace: list[str]
    missing_reason: str | None = None


def evaluate_requirement_against_equipment(
    req: TechnicalRequirement,
    eq: EquipmentRecord,
) -> ComplianceEvalResult:
    """Deterministically verify equipment attributes against a requirement."""
    trace: list[str] = []

    if req.parameter == "unknown_parameter" or req.rating_semantic == "unrecognized_semantic":
        return ComplianceEvalResult(
            state="UNRESOLVED",
            observed_value=None,
            observed_unit=None,
            evidence_conflict=False,
            conflict_details=None,
            evidence=[req.source_span],
            reasoning_trace=[f"Requirement parameter '{req.parameter}' is unrecognized; cannot verify automatically."],
            missing_reason=f"Unrecognized technical parameter '{req.parameter}' requires engineering review.",
        )

    # Match attributes strictly on BOTH parameter AND rating_semantic
    matching_attrs: list[EquipmentAttribute] = [
        a
        for a in eq.attributes
        if a.parameter == req.parameter
        and (
            a.rating_semantic == req.rating_semantic
            or a.rating_semantic == "generic"
            or req.rating_semantic == "generic"
        )
    ]

    if not matching_attrs:
        # Check if a related unit-similar rating exists (e.g. interrupting_rating when assembly_sccr is required)
        related = [a.parameter for a in eq.attributes if a.parameter != req.parameter]
        note = ""
        if req.parameter == "short_circuit_current_rating" and "interrupting_rating" in related:
            note = (
                " Note: Equipment datasheet lists breaker interrupting_rating (AIC), "
                "which does not establish assembly SCCR per NEC 110.10 / UL 1558."
            )
        trace.append(
            f"No documented '{req.parameter}' ({req.rating_semantic}) attribute found on {eq.equipment_id}.{note}"
        )
        return ComplianceEvalResult(
            state="UNRESOLVED",
            observed_value=None,
            observed_unit=None,
            evidence_conflict=False,
            conflict_details=None,
            evidence=[req.source_span],
            reasoning_trace=trace,
            missing_reason=f"Missing certified '{req.parameter}' ({req.rating_semantic}) evidence.{note}",
        )

    # Detect contradictory evidence across attributes
    if len(matching_attrs) > 1:
        distinct_canon = {(str(a.canonical_value), str(a.canonical_unit or a.unit or "")) for a in matching_attrs}
        if len(distinct_canon) > 1:
            # Check if explicit precedence differentiates them
            ranks = [a.precedence_rank for a in matching_attrs]
            if len(set(ranks)) == 1:
                conflict_msg = f"Conflicting values for '{req.parameter}' on {eq.equipment_id}: " + ", ".join(
                    f"{a.value} {a.unit or ''} ({a.source_document_id})" for a in matching_attrs
                )
                return ComplianceEvalResult(
                    state="UNRESOLVED",
                    observed_value=matching_attrs[0].value,
                    observed_unit=matching_attrs[0].unit,
                    evidence_conflict=True,
                    conflict_details=conflict_msg,
                    evidence=[req.source_span] + [a.evidence for a in matching_attrs],
                    reasoning_trace=[conflict_msg],
                    missing_reason=conflict_msg,
                )
            matching_attrs.sort(key=lambda x: x.precedence_rank, reverse=True)

    attr = matching_attrs[0]
    ev_list = [req.source_span, attr.evidence]

    # Check qualifier compatibility (e.g. 30-cycle withstand duration or UL 1558)
    qual_ok, qual_msg = check_qualifiers_compatible(req.qualifiers, attr.qualifiers)
    if not qual_ok:
        trace.append(f"Qualifier check unresolved: {qual_msg}")
        return ComplianceEvalResult(
            state="UNRESOLVED",
            observed_value=attr.value,
            observed_unit=attr.unit,
            evidence_conflict=False,
            conflict_details=None,
            evidence=ev_list,
            reasoning_trace=trace,
            missing_reason=qual_msg,
        )

    # Boolean / Obligation evaluation
    if req.operator in ("required", "optional"):
        if req.operator == "optional":
            trace.append(f"Requirement '{req.parameter}' is optional; equipment satisfied.")
            return ComplianceEvalResult("SATISFIED", attr.value, attr.unit, False, None, ev_list, trace)
        obs_bool = (
            bool(attr.value) if isinstance(attr.value, bool) else str(attr.value).lower() in {"true", "included", "yes"}
        )
        state: Literal["SATISFIED", "VIOLATED"] = "SATISFIED" if obs_bool else "VIOLATED"
        trace.append(f"Mandatory obligation '{req.parameter}': equipment has {obs_bool} -> {state}.")
        return ComplianceEvalResult(state, attr.value, attr.unit, False, None, ev_list, trace)

    # NEMA categorical enclosure evaluation
    if req.parameter == "enclosure_nema_type" and isinstance(req.value, str) and isinstance(attr.value, str):
        req_nema = req.value.strip().upper()
        obs_nema = attr.value.strip().upper()
        allowed = NEMA_COMPATIBILITY.get(req_nema, {req_nema})
        state = "SATISFIED" if obs_nema in allowed else "VIOLATED"
        trace.append(f"Enclosure check: required {req_nema}, observed {obs_nema} -> {state}.")
        return ComplianceEvalResult(state, attr.value, attr.unit, False, None, ev_list, trace)

    # Numerical evaluation via Pint canonical normalization
    if isinstance(req.value, (int, float)) and isinstance(attr.value, (int, float)):
        req_norm = normalize_quantity(float(req.value), req.unit, req.parameter)
        obs_norm = normalize_quantity(float(attr.value), attr.unit, req.parameter)
        if req_norm is None or obs_norm is None or req_norm.canonical_unit != obs_norm.canonical_unit:
            msg = (
                f"Incompatible or invalid units for '{req.parameter}': required '{req.unit}' vs observed '{attr.unit}'."
            )
            return ComplianceEvalResult("UNRESOLVED", attr.value, attr.unit, False, None, ev_list, [msg], msg)

        if not (math.isfinite(obs_norm.canonical_value) and math.isfinite(req_norm.canonical_value)):
            msg = f"Non-finite value encountered for '{req.parameter}'."
            return ComplianceEvalResult("UNRESOLVED", attr.value, attr.unit, False, None, ev_list, [msg], msg)

        passed = evaluate_numeric_operator(obs_norm.canonical_value, req.operator, req_norm.canonical_value)
        if passed is None:
            msg = f"Unsupported operator '{req.operator}' for '{req.parameter}'."
            return ComplianceEvalResult("UNRESOLVED", attr.value, attr.unit, False, None, ev_list, [msg], msg)

        state = "SATISFIED" if passed else "VIOLATED"
        trace.append(
            f"Normalized check: observed {obs_norm.canonical_value} {obs_norm.canonical_unit} "
            f"{req.operator} required {req_norm.canonical_value} {req_norm.canonical_unit} -> {state}."
        )
        return ComplianceEvalResult(state, attr.value, attr.unit, False, None, ev_list, trace)

    # Fallback string equality
    if str(attr.value).strip().lower() == str(req.value).strip().lower():
        return ComplianceEvalResult("SATISFIED", attr.value, attr.unit, False, None, ev_list, ["Exact value match."])
    return ComplianceEvalResult("VIOLATED", attr.value, attr.unit, False, None, ev_list, ["Value mismatch."])


def extract_confidence_features(
    req: TechnicalRequirement,
    eval_res: ComplianceEvalResult,
    ev_validation_status: str,
    alignment_score: float,
) -> dict[str, float]:
    """Compute raw evidence-quality features for confidence modeling / calibration."""
    return {
        "source_completeness": 1.0 if eval_res.observed_value is not None else 0.0,
        "extraction_consistency": float(req.confidence or 0.5),
        "clause_alignment_quality": float(alignment_score),
        "entity_linking_certainty": 1.0 if eval_res.missing_reason is None else 0.25,
        "evidence_conflict_flag": 1.0 if eval_res.evidence_conflict else 0.0,
        "requirement_ambiguity_flag": 1.0 if req.parameter == "unknown_parameter" else 0.0,
        "independent_verification_passed": 1.0
        if ev_validation_status in {"verified_verbatim", "verified_normalized"}
        else 0.0,
    }


def compute_heuristic_confidence(features: dict[str, float]) -> float:
    """Compute raw heuristic confidence from evidence-quality features (uncalibrated)."""
    score = (
        0.30 * features["source_completeness"]
        + 0.20 * features["extraction_consistency"]
        + 0.15 * features["clause_alignment_quality"]
        + 0.15 * features["entity_linking_certainty"]
        + 0.20 * features["independent_verification_passed"]
        - 0.35 * features["evidence_conflict_flag"]
        - 0.35 * features["requirement_ambiguity_flag"]
    )
    return round(max(0.05, min(0.99, score)), 4)
