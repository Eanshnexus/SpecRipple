"""Phase 0 acceptance tests for shared schemas, configuration, and evidence contracts."""

from pathlib import Path

from specripple.config import Settings
from specripple.schemas import (
    CounterfactualRequest,
    DeltaIntelligenceOutput,
    EvidenceItem,
    FindingContract,
    ImpactIntelligenceOutput,
    RecoveryIntelligenceOutput,
    RequirementChange,
    TechnicalRequirement,
)


def test_settings_offline_default(tmp_path: Path) -> None:
    settings = Settings.load(root_dir=tmp_path)
    assert settings.enable_llm is False
    assert settings.max_upload_bytes == 25 * 1024 * 1024
    assert settings.db_path == tmp_path / "data" / "specripple.db"


def test_evidence_and_finding_contract_roundtrip() -> None:
    ev = EvidenceItem(
        document_id="doc-spec-v2",
        document_version="2.0",
        filename="spec_rev2.pdf",
        page=3,
        char_start=120,
        char_end=195,
        quote="Minimum assembly short-circuit current rating (SCCR) shall be 65 kA RMS sym.",
        role="revised_requirement",
        document_hash="a" * 64,
        extraction_method="pymupdf_canonical",
    )
    finding = FindingContract(
        finding_id="find-001",
        status="UNRESOLVED",
        confidence=None,
        evidence=[ev],
        reasoning_trace=["Missing busbar short-time withstand rating in datasheet."],
        escalate=True,
    )
    payload = finding.model_dump()
    restored = FindingContract.model_validate(payload)
    assert restored.status == "UNRESOLVED"
    assert restored.evidence[0].page == 3
    assert restored.escalate is True


def test_specialist_output_schemas_compose() -> None:
    ev = EvidenceItem(
        document_id="doc-1",
        filename="spec.pdf",
        page=1,
        char_start=0,
        char_end=20,
        quote="SCCR >= 65 kA",
        document_hash="b" * 64,
    )
    req = TechnicalRequirement(
        requirement_id="req-1",
        clause_number="2.1.3",
        parameter="short_circuit_current_rating",
        rating_semantic="assembly_sccr",
        operator=">=",
        value=65.0,
        unit="kA",
        canonical_value=65000.0,
        canonical_unit="A",
        document_id="doc-1",
        source_span=ev,
    )
    change = RequirementChange(
        change_id="chg-1",
        change_category="MATERIAL",
        material_subtype="TIGHTENED",
        parameter="short_circuit_current_rating",
        rating_semantic="assembly_sccr",
        revised_requirement=req,
        explanation="Increased from 50 kA to 65 kA",
        evidence=[ev],
    )
    delta = DeltaIntelligenceOutput(project_id="proj-test", changes=[change])
    assert len(delta.changes) == 1
    assert delta.changes[0].revised_requirement is not None
    assert delta.changes[0].revised_requirement.rating_semantic == "assembly_sccr"

    impact = ImpactIntelligenceOutput(
        project_id="proj-test",
        schedule_impact={"baseline_completion_day": 100},
    )
    assert impact.schedule_impact.baseline_completion_day == 100

    recovery = RecoveryIntelligenceOutput(
        project_id="proj-test",
        status="NO_ACTION_REQUIRED",
        baseline_completion_day=100,
    )
    assert recovery.status == "NO_ACTION_REQUIRED"

    cf = CounterfactualRequest(project_id="proj-test", daily_delay_cost_cents=5_000_000)
    assert cf.daily_delay_cost_cents == 5_000_000
