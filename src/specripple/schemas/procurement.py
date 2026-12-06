"""Procurement, schedule, and project document schemas."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from specripple.schemas.evidence import EvidenceItem


class DocumentRecord(BaseModel):
    """Ingested project document metadata and integrity hash."""

    document_id: str
    document_type: Literal[
        "spec_original",
        "spec_revised",
        "addendum",
        "datasheet",
        "purchase_order",
        "quotation",
        "submittal_register",
        "correspondence",
        "inventory",
        "schedule",
        "recovery_catalog",
        "precedence_rules",
    ]
    filename: str
    filepath: str
    document_version: str = "1.0"
    document_hash: str
    effective_date: str | None = None
    precedence_rank: int = 0
    scope: list[str] = Field(default_factory=list)
    synthetic: bool = False
    generator_seed: int | None = None
    page_count: int = 1
    extraction_status: str = "ingested"


class EquipmentAttribute(BaseModel):
    """Observed technical attribute of an equipment item backed by evidence."""

    parameter: str
    rating_semantic: str = "generic"
    value: float | str | bool
    unit: str | None = None
    canonical_value: float | str | bool | None = None
    canonical_unit: str | None = None
    qualifiers: dict[str, Any] = Field(default_factory=dict)
    source_document_id: str
    precedence_rank: int = 0
    evidence: EvidenceItem


class EquipmentRecord(BaseModel):
    """Equipment item or substitution candidate in procurement."""

    equipment_id: str
    name: str
    category: str
    manufacturer: str
    model_number: str
    is_substitution_candidate: bool = False
    attributes: list[EquipmentAttribute] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    synthetic: bool = False


class PurchaseOrderRecord(BaseModel):
    """Purchase order line item committing equipment procurement."""

    po_id: str
    po_number: str
    supplier: str
    equipment_id: str
    equipment_category: str
    quantity: int = 1
    unit_cost_cents: int = 0
    total_cost_cents: int = 0
    committed_delivery_day: int
    status: Literal["DRAFT", "ISSUED", "IN_MANUFACTURING", "SHIPPED", "DELIVERED", "CANCELLED"]
    amendment_allowed: bool = True
    evidence: list[EvidenceItem] = Field(default_factory=list)
    synthetic: bool = False


class SubmittalApprovalRecord(BaseModel):
    """Submittal and engineering approval status for committed equipment."""

    submittal_id: str
    equipment_id: str
    po_id: str | None = None
    status: Literal["PENDING", "APPROVED", "APPROVED_AS_NOTED", "REJECTED", "REVALIDATION_REQUIRED"]
    approved_spec_version: str = "1.0"
    approval_date: str | None = None
    invalidated_by_material_change: bool = True
    revalidation_lead_days: int = 7
    evidence: list[EvidenceItem] = Field(default_factory=list)


class InventoryRecord(BaseModel):
    """Warehouse or OFCI inventory item."""

    inventory_id: str
    equipment_id: str
    equipment_category: str
    quantity_available: int
    allocated_to_po_id: str | None = None
    location: str = "Main Warehouse"
    unit_value_cents: int = 0
    delivery_days: int = 3
    evidence: list[EvidenceItem] = Field(default_factory=list)


class ScheduleActivity(BaseModel):
    """Construction schedule node in a precedence DAG (Finish-to-Start)."""

    activity_id: str
    name: str
    activity_type: Literal[
        "PROCUREMENT",
        "SUBMITTAL",
        "MANUFACTURING",
        "DELIVERY",
        "INSTALLATION",
        "COMMISSIONING",
        "MILESTONE",
    ]
    duration_days: int = Field(ge=0)
    predecessors: list[str] = Field(default_factory=list)
    linked_po_id: str | None = None
    linked_equipment_id: str | None = None
    early_start_day: int = 0
    early_finish_day: int = 0
    is_milestone: bool = False
    evidence: list[EvidenceItem] = Field(default_factory=list)


class RecoveryActionOption(BaseModel):
    """Documented feasible or conditional recovery option from project catalog."""

    action_id: str
    action_type: Literal[
        "UPGRADE_EQUIPMENT",
        "AMEND_PO",
        "EXPEDITE_DELIVERY",
        "REORDER_ALT_SUPPLIER",
        "REALLOCATE_INVENTORY",
        "SPLIT_PACKAGE",
        "RESCHEDULE_INSTALLATION",
        "REQUEST_EVIDENCE_RFI",
        "REQUEST_ENGINEERING_APPROVAL",
    ]
    title: str
    target_po_id: str | None = None
    target_equipment_id: str | None = None
    replacement_equipment_id: str | None = None
    inventory_id: str | None = None
    affected_activity_id: str | None = None
    direct_cost_cents: int = 0
    disruption_cost_cents: int = 0
    lead_time_days: int = 0
    delivery_day_override: int | None = None
    requires_engineering_approval: bool = False
    approval_granted: bool = True
    is_safety_critical_waiver: bool = False
    resolves_requirements: list[str] = Field(default_factory=list)
    satisfies_quantity: int | None = None
    mutually_exclusive_group: str | None = None
    depends_on_action_ids: list[str] = Field(default_factory=list)
    supplier_available: bool = True
    resource_units_required: int = 0
    hypothetical: bool = False
    evidence: list[EvidenceItem] = Field(default_factory=list)


class ProjectPrecedenceRule(BaseModel):
    """Explicit documented precedence rule between specifications/addenda/datasheets."""

    rule_id: str
    higher_authority: str
    lower_authority: str
    scope: str = "all"
    description: str
    evidence: EvidenceItem | None = None


class ProjectBundle(BaseModel):
    """Complete ingested project state stored for analysis."""

    project_id: str
    project_name: str
    synthetic: bool = False
    generator_seed: int | None = None
    budget_cap_cents: int = 100_000_000
    daily_delay_cost_cents: int = 2_500_000
    available_crew_units: int = 10
    baseline_completion_day: int = 120
    documents: list[DocumentRecord] = Field(default_factory=list)
    equipment: list[EquipmentRecord] = Field(default_factory=list)
    purchase_orders: list[PurchaseOrderRecord] = Field(default_factory=list)
    submittals: list[SubmittalApprovalRecord] = Field(default_factory=list)
    inventory: list[InventoryRecord] = Field(default_factory=list)
    schedule: list[ScheduleActivity] = Field(default_factory=list)
    recovery_options: list[RecoveryActionOption] = Field(default_factory=list)
    precedence_rules: list[ProjectPrecedenceRule] = Field(default_factory=list)
    compound_constraints: list[dict[str, Any]] = Field(default_factory=list)
