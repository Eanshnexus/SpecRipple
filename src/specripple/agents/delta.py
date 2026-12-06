"""Delta Intelligence specialist agent.

Extracts, normalizes, aligns, applies precedence rules, and classifies
engineering specification changes across revisions and addenda.
"""

from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Any, Literal

from specripple.extraction.spec_parser import extract_requirements_from_document
from specripple.extraction.units import check_qualifiers_compatible, quantities_equivalent
from specripple.schemas.procurement import ProjectBundle, ProjectPrecedenceRule
from specripple.schemas.requirements import (
    DeltaIntelligenceOutput,
    RequirementChange,
    TechnicalRequirement,
)
from specripple.semantic.aligner import align_requirements


def _find_applicable_precedence(
    rules: list[ProjectPrecedenceRule],
    higher: str,
    lower: str,
    applies_to: list[str],
) -> ProjectPrecedenceRule | None:
    for rule in rules:
        if rule.higher_authority == higher and rule.lower_authority == lower:
            if rule.scope == "all" or any(cat == rule.scope for cat in applies_to):
                return rule
    return None


def _requirements_differ(a: TechnicalRequirement, b: TechnicalRequirement, enable_unit_norm: bool) -> bool:
    if a.operator != b.operator:
        return True
    if isinstance(a.value, bool) or isinstance(b.value, bool):
        return a.value != b.value
    if isinstance(a.value, (int, float)) and isinstance(b.value, (int, float)):
        if enable_unit_norm:
            return not quantities_equivalent(float(a.value), a.unit, float(b.value), b.unit, a.parameter)
        return not (math.isclose(float(a.value), float(b.value)) and (a.unit or "") == (b.unit or ""))
    return str(a.value) != str(b.value)


def _merge_addenda(
    rev_reqs: list[TechnicalRequirement],
    addendum_reqs: list[TechnicalRequirement],
    rules: list[ProjectPrecedenceRule],
    apply_precedence: bool,
    enable_unit_norm: bool,
) -> tuple[list[TechnicalRequirement], list[tuple[TechnicalRequirement, TechnicalRequirement]], list[str]]:
    """Apply addendum requirements over revised specification respecting precedence rules."""
    if not addendum_reqs:
        return rev_reqs, [], []

    merged = list(rev_reqs)
    conflicts: list[tuple[TechnicalRequirement, TechnicalRequirement]] = []
    notes: list[str] = []

    for add_req in addendum_reqs:
        matched_idx: int | None = None
        for idx, r_req in enumerate(merged):
            if r_req.parameter == add_req.parameter and r_req.rating_semantic == add_req.rating_semantic:
                matched_idx = idx
                break

        if matched_idx is None:
            merged.append(add_req)
            notes.append(f"Addendum introduced requirement '{add_req.parameter}'.")
            continue

        base_req = merged[matched_idx]
        if not _requirements_differ(base_req, add_req, enable_unit_norm):
            continue

        rule = (
            _find_applicable_precedence(rules, "addendum", "spec_revised", add_req.applies_to)
            if apply_precedence
            else None
        )
        if rule is not None:
            merged[matched_idx] = add_req.model_copy(
                update={"precedence_rank": max(base_req.precedence_rank + 1, add_req.precedence_rank)}
            )
            notes.append(
                f"Precedence {rule.rule_id} applied: Addendum '{add_req.clause_number}' supersedes "
                f"Rev '{base_req.clause_number}' on '{add_req.parameter}'."
            )
        else:
            conflicts.append((base_req, add_req))
            notes.append(
                f"Unresolved conflict between '{base_req.document_id}' and '{add_req.document_id}' "
                f"on '{add_req.parameter}' (no applicable precedence rule)."
            )

    return merged, conflicts, notes


def _classify_pair(
    orig: TechnicalRequirement | None,
    rev: TechnicalRequirement | None,
    enable_unit_norm: bool,
) -> tuple[
    Literal["MATERIAL", "EDITORIAL", "EQUIVALENT_REWRITE", "AMBIGUOUS"],
    Literal["TIGHTENED", "RELAXED", "INTRODUCED", "REMOVED", "MODIFIED", "COMPOUND", "CONFLICTING", "NONE"],
    str,
]:
    if orig is None and rev is not None:
        if rev.parameter == "unknown_parameter":
            return "AMBIGUOUS", "NONE", f"Unrecognized requirement parameter in '{rev.source_span.quote}'."
        return "MATERIAL", "INTRODUCED", f"New requirement '{rev.parameter}' introduced in revision."

    if orig is not None and rev is None:
        return "MATERIAL", "REMOVED", f"Requirement '{orig.parameter}' removed in revision."

    assert orig is not None and rev is not None
    if orig.parameter == "unknown_parameter" or rev.parameter == "unknown_parameter":
        return "AMBIGUOUS", "NONE", "Unrecognized engineering parameter; cannot classify reliably."

    # Check qualifier compatibility (e.g. 30-cycle vs missing/different cycle)
    quals_ok, qual_msg = check_qualifiers_compatible(rev.qualifiers, orig.qualifiers)
    quals_rev_ok, _ = check_qualifiers_compatible(orig.qualifiers, rev.qualifiers)
    if not (quals_ok and quals_rev_ok):
        return "AMBIGUOUS", "MODIFIED", f"Test condition or qualifier changed: {qual_msg}"

    # Boolean / Obligation shifts (optional <-> required)
    if orig.operator in ("optional", "required") or rev.operator in ("optional", "required"):
        if orig.operator == rev.operator:
            if orig.source_span.quote != rev.source_span.quote:
                return "EDITORIAL", "NONE", f"Editorial rewording of '{rev.parameter}' obligation."
            return "EDITORIAL", "NONE", f"Unchanged obligation for '{rev.parameter}'."
        if orig.operator == "optional" and rev.operator == "required":
            return "MATERIAL", "INTRODUCED", f"Obligation for '{rev.parameter}' changed from optional to mandatory."
        if orig.operator == "required" and rev.operator == "optional":
            return "MATERIAL", "RELAXED", f"Obligation for '{rev.parameter}' relaxed from mandatory to optional."
        return "MATERIAL", "MODIFIED", f"Obligation modified for '{rev.parameter}'."

    # Numeric comparison
    if isinstance(orig.value, (int, float)) and isinstance(rev.value, (int, float)):
        o_val = (
            float(orig.canonical_value)
            if (enable_unit_norm and orig.canonical_value is not None)
            else float(orig.value)
        )
        r_val = (
            float(rev.canonical_value) if (enable_unit_norm and rev.canonical_value is not None) else float(rev.value)
        )
        o_unit = orig.canonical_unit if enable_unit_norm else (orig.unit or "")
        r_unit = rev.canonical_unit if enable_unit_norm else (rev.unit or "")

        same_unit_family = (o_unit or "") == (r_unit or "")
        is_close_val = math.isclose(o_val, r_val, rel_tol=1e-4, abs_tol=1e-6)
        if orig.operator == rev.operator and same_unit_family and is_close_val:
            if (orig.unit or "").lower() != (rev.unit or "").lower():
                return (
                    "EQUIVALENT_REWRITE",
                    "NONE",
                    f"Equivalent unit rewrite: {orig.value} {orig.unit} == {rev.value} {rev.unit}.",
                )
            return (
                "EDITORIAL",
                "NONE",
                f"Editorial/clause-order change only for '{rev.parameter}' ({rev.value} {rev.unit}).",
            )

        if orig.operator == ">=" and rev.operator == ">=":
            subtype: Literal["TIGHTENED", "RELAXED", "MODIFIED"] = (
                "TIGHTENED" if r_val > o_val else ("RELAXED" if r_val < o_val else "MODIFIED")
            )
            return (
                "MATERIAL",
                subtype,
                f"Minimum '{rev.parameter}' {subtype.lower()}: {orig.value} {orig.unit} -> {rev.value} {rev.unit}.",
            )
        if orig.operator == "<=" and rev.operator == "<=":
            subtype = "TIGHTENED" if r_val < o_val else ("RELAXED" if r_val > o_val else "MODIFIED")
            return (
                "MATERIAL",
                subtype,
                f"Maximum '{rev.parameter}' {subtype.lower()}: {orig.value} {orig.unit} -> {rev.value} {rev.unit}.",
            )
        return (
            "MATERIAL",
            "MODIFIED",
            f"Modified '{rev.parameter}': {orig.operator} {orig.value} {orig.unit} "
            f"-> {rev.operator} {rev.value} {rev.unit}.",
        )

    # Categorical / string comparison
    if str(orig.value) == str(rev.value) and orig.operator == rev.operator:
        return "EDITORIAL", "NONE", f"Editorial wording change for '{rev.parameter}'."
    return "MATERIAL", "MODIFIED", f"Changed '{rev.parameter}' from {orig.value} to {rev.value}."


def run_delta_intelligence(
    bundle: ProjectBundle,
    project_dir: Path,
    enable_semantic: bool = True,
    enable_unit_norm: bool = True,
    apply_precedence: bool = True,
    apply_compound: bool = True,
) -> DeltaIntelligenceOutput:
    """Execute Delta Intelligence across original, revised, and addendum documents."""
    t0 = time.perf_counter()

    orig_reqs: list[TechnicalRequirement] = []
    rev_reqs: list[TechnicalRequirement] = []
    add_reqs: list[TechnicalRequirement] = []
    orig_ids: list[str] = []
    rev_ids: list[str] = []
    add_ids: list[str] = []

    for doc in bundle.documents:
        fpath = (project_dir / doc.filepath).resolve()
        if not fpath.is_relative_to(project_dir.resolve()) or not fpath.is_file():
            continue
        if doc.document_type == "spec_original":
            orig_ids.append(doc.document_id)
            orig_reqs.extend(
                extract_requirements_from_document(
                    fpath, doc.document_id, doc.document_version, doc.precedence_rank, doc.effective_date
                )
            )
        elif doc.document_type == "spec_revised":
            rev_ids.append(doc.document_id)
            rev_reqs.extend(
                extract_requirements_from_document(
                    fpath, doc.document_id, doc.document_version, doc.precedence_rank, doc.effective_date
                )
            )
        elif doc.document_type == "addendum":
            add_ids.append(doc.document_id)
            add_reqs.extend(
                extract_requirements_from_document(
                    fpath, doc.document_id, doc.document_version, doc.precedence_rank, doc.effective_date
                )
            )

    effective_rev, conflicts, prec_notes = _merge_addenda(
        rev_reqs, add_reqs, bundle.precedence_rules, apply_precedence, enable_unit_norm
    )

    pairs = align_requirements(orig_reqs, effective_rev, enable_semantic=enable_semantic)
    changes: list[RequirementChange] = []
    conflicted_params = {(b.parameter, b.rating_semantic) for b, _ in conflicts}

    # Map compound triggers
    compound_by_param: dict[str, str] = {}
    if apply_compound:
        for cc in bundle.compound_constraints:
            gid = str(cc.get("group_id", "COMPOUND"))
            if "trigger_parameter" in cc:
                compound_by_param[cc["trigger_parameter"]] = gid
            if "coupled_parameter" in cc:
                compound_by_param[cc["coupled_parameter"]] = gid

    for idx, pair in enumerate(pairs, start=1):
        ref = pair.rev or pair.orig
        assert ref is not None
        if (ref.parameter, ref.rating_semantic) in conflicted_params:
            base_c, add_c = next(
                (b, a)
                for b, a in conflicts
                if b.parameter == ref.parameter and b.rating_semantic == ref.rating_semantic
            )
            ev_list = [
                e
                for e in [pair.orig.source_span if pair.orig else None, base_c.source_span, add_c.source_span]
                if e is not None
            ]
            changes.append(
                RequirementChange(
                    change_id=f"CHG-{idx:03d}",
                    change_category="AMBIGUOUS",
                    material_subtype="CONFLICTING",
                    parameter=ref.parameter,
                    rating_semantic=ref.rating_semantic,
                    original_requirement=pair.orig,
                    revised_requirement=pair.rev,
                    alignment_score=pair.score,
                    alignment_method=pair.method,
                    explanation=(
                        f"Conflicting values between {base_c.document_id} ({base_c.value} {base_c.unit}) and "
                        f"{add_c.document_id} ({add_c.value} {add_c.unit}) without established precedence."
                    ),
                    evidence=ev_list,
                    confidence=0.35,
                    ambiguous_reason="Conflicting addenda without project precedence rule.",
                )
            )
            continue

        cat, sub, expl = _classify_pair(pair.orig, pair.rev, enable_unit_norm=enable_unit_norm)
        evs = []
        if pair.orig:
            evs.append(pair.orig.source_span)
        if pair.rev:
            evs.append(pair.rev.source_span)

        prec_applied = None
        if pair.rev and pair.rev.document_id in add_ids:
            rule = _find_applicable_precedence(bundle.precedence_rules, "addendum", "spec_revised", pair.rev.applies_to)
            if rule:
                prec_applied = rule.rule_id

        conf_val = pair.rev.confidence if pair.rev else (pair.orig.confidence if pair.orig else 0.5)
        if cat == "AMBIGUOUS":
            conf_val = min(conf_val or 0.5, 0.40)

        changes.append(
            RequirementChange(
                change_id=f"CHG-{idx:03d}",
                change_category=cat,
                material_subtype=sub,
                parameter=ref.parameter,
                rating_semantic=ref.rating_semantic,
                original_requirement=pair.orig,
                revised_requirement=pair.rev,
                alignment_score=pair.score,
                alignment_method=pair.method,
                explanation=expl,
                precedence_applied=prec_applied,
                compound_group_id=compound_by_param.get(ref.parameter) if cat == "MATERIAL" else None,
                evidence=evs,
                confidence=conf_val,
                ambiguous_reason=expl if cat == "AMBIGUOUS" else None,
            )
        )

    summary: dict[str, int] = {
        "total_changes": len(changes),
        "material": sum(1 for c in changes if c.change_category == "MATERIAL"),
        "equivalent_rewrite": sum(1 for c in changes if c.change_category == "EQUIVALENT_REWRITE"),
        "editorial": sum(1 for c in changes if c.change_category == "EDITORIAL"),
        "ambiguous": sum(1 for c in changes if c.change_category == "AMBIGUOUS"),
    }
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    meta: dict[str, Any] = {
        "agent": "Delta Intelligence",
        "mode": "offline_hybrid" if enable_semantic else "rule_only",
        "model": "tfidf_char_word_cosine_v1" if enable_semantic else "exact_rule_matcher",
        "external_api_cost_usd": 0.0,
        "latency_ms": elapsed_ms,
        "enable_unit_norm": enable_unit_norm,
        "apply_precedence": apply_precedence,
    }

    return DeltaIntelligenceOutput(
        project_id=bundle.project_id,
        original_doc_ids=orig_ids,
        revised_doc_ids=rev_ids,
        addendum_doc_ids=add_ids,
        extracted_original_count=len(orig_reqs),
        extracted_revised_count=len(effective_rev),
        changes=changes,
        summary=summary,
        precedence_notes=prec_notes,
        execution_metadata=meta,
    )
