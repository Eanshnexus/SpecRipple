"""Phase 7 tests: hardcoding audit, confidence calibration, and evaluation sanity."""

from pathlib import Path

from scripts.audit_hardcoding import audit_repository

from specripple.confidence.calibrator import ConfidenceCalibrator, compute_calibration_metrics


def test_hardcoding_audit_passes() -> None:
    root = Path(__file__).resolve().parents[1]
    violations = audit_repository(root)
    assert violations == [], f"Hardcoding violations detected: {violations}"


def test_confidence_calibrator_fit_and_metrics(tmp_path: Path) -> None:
    feats = [
        {
            "source_completeness": 1.0,
            "extraction_consistency": 0.95,
            "clause_alignment_quality": 0.9,
            "entity_linking_certainty": 1.0,
            "evidence_conflict_flag": 0.0,
            "requirement_ambiguity_flag": 0.0,
            "independent_verification_passed": 1.0,
        },
        {
            "source_completeness": 1.0,
            "extraction_consistency": 0.90,
            "clause_alignment_quality": 0.85,
            "entity_linking_certainty": 1.0,
            "evidence_conflict_flag": 0.0,
            "requirement_ambiguity_flag": 0.0,
            "independent_verification_passed": 1.0,
        },
        {
            "source_completeness": 0.0,
            "extraction_consistency": 0.40,
            "clause_alignment_quality": 0.50,
            "entity_linking_certainty": 0.25,
            "evidence_conflict_flag": 1.0,
            "requirement_ambiguity_flag": 0.0,
            "independent_verification_passed": 0.0,
        },
        {
            "source_completeness": 0.0,
            "extraction_consistency": 0.50,
            "clause_alignment_quality": 0.60,
            "entity_linking_certainty": 0.25,
            "evidence_conflict_flag": 0.0,
            "requirement_ambiguity_flag": 1.0,
            "independent_verification_passed": 0.0,
        },
    ]
    labels = [1, 1, 0, 0]
    cal = ConfidenceCalibrator.fit(feats, labels)
    save_path = tmp_path / "cal.json"
    cal.save(save_path)
    loaded = ConfidenceCalibrator.load(save_path)
    assert loaded is not None

    probs = [loaded.predict_proba(f) for f in feats]
    assert probs[0] > probs[2]
    m = compute_calibration_metrics(probs, labels, n_bins=2)
    assert m["brier_score"] is not None
    assert 0.0 <= m["brier_score"] <= 1.0
