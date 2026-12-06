"""Phase 0 acceptance tests for unit normalization and independent evidence verification."""

from pathlib import Path

from reportlab.pdfgen import canvas

from specripple.evidence_check import compute_file_sha256, verify_evidence_item
from specripple.extraction.units import (
    check_qualifiers_compatible,
    evaluate_numeric_operator,
    normalize_quantity,
    quantities_equivalent,
)
from specripple.schemas.evidence import EvidenceItem


def test_unit_normalization_equivalent_values() -> None:
    assert quantities_equivalent(480.0, "V", 0.48, "kV", "nominal_voltage")
    assert quantities_equivalent(50.0, "kA", 50000.0, "A", "short_circuit_current_rating")
    assert quantities_equivalent(1.5, "MVA", 1500.0, "kVA", "transformer_capacity")
    assert quantities_equivalent(250.0, "tons", 879.213, "kW", "cooling_capacity", rel_tol=1e-3)


def test_non_finite_and_invalid_unit_rejected() -> None:
    assert normalize_quantity(float("nan"), "kA") is None
    assert normalize_quantity(float("inf"), "V") is None
    assert normalize_quantity(65.0, "nonexistent_unit_xyz") is None


def test_qualifier_mismatch_detected() -> None:
    ok, msg = check_qualifiers_compatible(
        {"duration_cycles": 30, "standard": "IEEE C37.20.1"},
        {"standard": "IEEE C37.20.1"},
    )
    assert ok is False
    assert "duration_cycles" in msg

    ok2, _ = check_qualifiers_compatible(
        {"duration_cycles": 30},
        {"duration_cycles": 30, "standard": "IEEE C37.20.1"},
    )
    assert ok2 is True


def test_numeric_operator_evaluation() -> None:
    assert evaluate_numeric_operator(80000.0, ">=", 65000.0) is True
    assert evaluate_numeric_operator(50000.0, ">=", 65000.0) is False
    assert evaluate_numeric_operator(480.0, "==", 480.0) is True


def test_evidence_checker_pdf_and_tamper_detection(tmp_path: Path) -> None:
    pdf_path = tmp_path / "spec_test.pdf"
    c = canvas.Canvas(str(pdf_path))
    c.drawString(72, 720, "2.1.3 Short-Circuit Current Rating: Minimum 65 kA RMS symmetrical.")
    c.showPage()
    c.save()

    file_hash = compute_file_sha256(pdf_path)

    valid_ev = EvidenceItem(
        document_id="doc-pdf",
        filename="spec_test.pdf",
        page=1,
        quote="Minimum 65 kA RMS symmetrical.",
        document_hash=file_hash,
    )
    res = verify_evidence_item(valid_ev, 0, tmp_path, expected_value=65.0, claim_tokens=["65", "kA", "symmetrical"])
    assert res.file_exists is True
    assert res.hash_matches is True
    assert res.verbatim_match is True
    assert res.value_consistent is True
    assert res.status == "verified_verbatim"

    # Fabricated quote
    fake_ev = valid_ev.model_copy(update={"quote": "Minimum 100 kA RMS symmetrical."})
    res_fake = verify_evidence_item(fake_ev, 0, tmp_path)
    assert res_fake.verbatim_match is False
    assert res_fake.status == "mismatch"

    # Wrong hash
    bad_hash_ev = valid_ev.model_copy(update={"document_hash": "0" * 64})
    res_hash = verify_evidence_item(bad_hash_ev, 0, tmp_path)
    assert res_hash.hash_matches is False
    assert res_hash.status == "mismatch"

    # Path traversal blocked
    trav_ev = valid_ev.model_copy(update={"filename": "../outside.pdf"})
    res_trav = verify_evidence_item(trav_ev, 0, tmp_path)
    assert res_trav.file_exists is False
    assert res_trav.status == "missing_source"
