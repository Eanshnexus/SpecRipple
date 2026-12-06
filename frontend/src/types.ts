export interface EvidenceItem {
  document_id: string;
  document_version: string;
  filename: string;
  page: number | null;
  row_id: string | null;
  column: string | null;
  char_start: number | null;
  char_end: number | null;
  quote: string;
  role: string;
  document_hash: string;
  extraction_method: string;
}

export interface EvidenceValidationResult {
  evidence_index: number;
  document_id: string;
  filename: string;
  file_exists: boolean;
  hash_matches: boolean;
  location_exists: boolean;
  verbatim_match: boolean;
  whitespace_normalized_match: boolean;
  value_consistent: boolean | null;
  relevance_score: number;
  status: string;
  details: string;
}

export interface TechnicalRequirement {
  requirement_id: string;
  clause_number: string;
  clause_title: string;
  parameter: string;
  rating_semantic: string;
  operator: string;
  value: number | string | boolean | null;
  unit: string | null;
  canonical_value: number | string | boolean | null;
  canonical_unit: string | null;
  qualifiers: Record<string, unknown>;
  applies_to: string[];
  document_id: string;
  document_version: string;
  source_span: EvidenceItem;
  confidence: number | null;
}

export interface RequirementChange {
  change_id: string;
  change_category: "MATERIAL" | "EDITORIAL" | "EQUIVALENT_REWRITE" | "AMBIGUOUS";
  material_subtype: string;
  parameter: string;
  rating_semantic: string;
  original_requirement: TechnicalRequirement | null;
  revised_requirement: TechnicalRequirement | null;
  alignment_score: number;
  alignment_method: string;
  explanation: string;
  precedence_applied: string | null;
  compound_group_id: string | null;
  evidence: EvidenceItem[];
  confidence: number | null;
  ambiguous_reason: string | null;
}

export interface DeltaOutput {
  project_id: string;
  original_doc_ids: string[];
  revised_doc_ids: string[];
  addendum_doc_ids: string[];
  extracted_original_count: number;
  extracted_revised_count: number;
  changes: RequirementChange[];
  summary: Record<string, number>;
  precedence_notes: string[];
  execution_metadata: Record<string, unknown>;
}

export interface RfiDraft {
  rfi_id: string;
  subject: string;
  affected_record_id: string;
  affected_record_type: string;
  requirement_id: string;
  missing_parameter: string;
  question: string;
  responsible_party: string | null;
  required_evidence: string;
  operational_consequence: string;
  priority: string;
  status: string;
}

export interface FindingContract {
  finding_id: string;
  status: "SATISFIED" | "VIOLATED" | "UNRESOLVED";
  confidence: number | null;
  confidence_type: "calibrated" | "heuristic_raw";
  evidence: EvidenceItem[];
  evidence_validations: EvidenceValidationResult[];
  reasoning_trace: string[];
  evidence_validation_status: string;
  escalate: boolean;
  escalation: { reason: string; rfi_draft: RfiDraft | null } | null;
}

export interface CommitmentEvaluation {
  eval_id: string;
  requirement_id: string;
  change_id: string | null;
  equipment_id: string;
  po_id: string | null;
  submittal_id: string | null;
  compliance_state: "SATISFIED" | "VIOLATED" | "UNRESOLVED";
  affected: boolean;
  revalidation_required: boolean;
  procurement_amendment_required: boolean;
  schedule_risk: boolean;
  human_review_required: boolean;
  evidence_conflict: boolean;
  conflict_details: string | null;
  observed_value: number | string | boolean | null;
  observed_unit: string | null;
  required_value: number | string | boolean | null;
  required_unit: string | null;
  finding: FindingContract;
}

export interface GraphNodeData {
  node_id: string;
  node_type: string;
  label: string;
  status: string;
  metadata: Record<string, unknown>;
}

export interface GraphEdgeData {
  edge_id: string;
  source: string;
  target: string;
  edge_type: string;
  status: string;
  origin: string;
  evidence: EvidenceItem[];
}

export interface ImpactOutput {
  project_id: string;
  evaluations: CommitmentEvaluation[];
  graph_nodes: GraphNodeData[];
  graph_edges: GraphEdgeData[];
  rfi_drafts: RfiDraft[];
  schedule_impact: {
    baseline_completion_day: number;
    unmitigated_completion_day: number | null;
    unmitigated_delay_days: number | null;
    affected_activities: string[];
    critical_path_activities: string[];
    float_absorbed_activities: string[];
    notes: string[];
  };
  summary: Record<string, number>;
  execution_metadata: Record<string, unknown>;
}

export interface ScheduleActivityResult {
  activity_id: string;
  name: string;
  activity_type: string;
  duration_days: number;
  early_start: number;
  early_finish: number;
  late_start: number;
  late_finish: number;
  total_float: number;
  is_critical: boolean;
  linked_po_id: string | null;
}

export interface RecoveryPlan {
  plan_id: string;
  rank: number;
  is_recommended: boolean;
  selected_action_ids: string[];
  selected_action_titles: string[];
  selected_action_types: string[];
  direct_cost_cents: number;
  disruption_cost_cents: number;
  delay_days: number;
  delay_cost_cents: number;
  total_impact_cents: number;
  project_completion_day: number;
  baseline_completion_day: number;
  affected_activities: string[];
  schedule: ScheduleActivityResult[];
  required_approvals: string[];
  constraint_checks: Record<string, boolean>;
  supporting_evidence: EvidenceItem[];
  hypothetical_assumptions: string[];
}

export interface RejectedOption {
  action_id: string;
  title: string;
  direct_cost_cents: number;
  rejection_reasons: string[];
  violated_constraints: string[];
  evidence: EvidenceItem[];
}

export interface RecoveryOutput {
  project_id: string;
  status: string;
  readiness_status?: string;
  partial_recovery?: boolean;
  optimality_proven: boolean;
  solver_name: string;
  solver_runtime_ms: number;
  baseline_completion_day: number;
  baseline_schedule: ScheduleActivityResult[];
  no_intervention_completion_day: number | null;
  no_intervention_delay_days: number | null;
  no_intervention_feasible: boolean;
  pareto_frontier: RecoveryPlan[];
  recommended_plan_id: string | null;
  rejected_options: RejectedOption[];
  unresolved_blockers: string[];
  infeasibility_reasons: string[];
  assumptions: Record<string, unknown>;
  execution_metadata: Record<string, unknown>;
}

export interface JobRecord {
  job_id: string;
  project_id: string;
  idempotency_key: string;
  status: string;
  current_stage: string;
  stages: Array<{
    stage: string;
    status: string;
    started_at: string | null;
    completed_at: string | null;
    message: string;
  }>;
  error_reason: string | null;
  created_at: string;
  updated_at: string;
  delta_result: DeltaOutput | null;
  impact_result: ImpactOutput | null;
  recovery_result: RecoveryOutput | null;
}

export interface ProjectSummary {
  project_id: string;
  project_name: string;
  split: string;
  synthetic: boolean;
}

export interface ProjectBundleData {
  project_id: string;
  project_name: string;
  synthetic: boolean;
  budget_cap_cents: number;
  daily_delay_cost_cents: number;
  available_crew_units: number;
  baseline_completion_day: number;
  documents: Array<{
    document_id: string;
    document_type: string;
    filename: string;
    document_version: string;
    document_hash: string;
    synthetic: boolean;
    page_count: number;
  }>;
  equipment: Array<{
    equipment_id: string;
    name: string;
    category: string;
    manufacturer: string;
    model_number: string;
  }>;
  purchase_orders: Array<{
    po_id: string;
    po_number: string;
    supplier: string;
    equipment_id: string;
    quantity: number;
    total_cost_cents: number;
    committed_delivery_day: number;
    status: string;
  }>;
  recovery_options: Array<{
    action_id: string;
    action_type: string;
    title: string;
    direct_cost_cents: number;
    lead_time_days: number;
    is_safety_critical_waiver: boolean;
    approval_granted: boolean;
  }>;
}

export interface HumanReviewItem {
  item_id: string;
  item_type: string;
  decision: string;
  reviewer_name: string;
  notes: string;
  updated_at: string | null;
}
