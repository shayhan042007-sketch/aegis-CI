export type UserRole = "COMPLAINANT" | "IO" | "ADMIN";

export type ComplaintStatus =
  | "SUBMITTED"
  | "UNDER_REVIEW"
  | "INFORMATION_REQUESTED"
  | "INFORMATION_RECEIVED"
  | "ACCEPTED_FOR_INVESTIGATION"
  | "REJECTED_CLOSED";

export const COMPLAINT_CATEGORIES = [
  "UPI / Payment Fraud",
  "Internet Banking Fraud",
  "Digital Arrest / Impersonation",
  "Phishing / OTP Fraud",
  "Social Media Fraud",
  "Investment / Trading Fraud",
  "Identity Theft",
  "Other Cybercrime",
] as const;

export interface UserPublic {
  id: string;
  full_name: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
  phone_number: string | null;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: UserPublic;
}

export interface HealthResponse {
  api_status: string;
  database_status: string;
  version: string;
}

export interface AuditLogEntry {
  id: number;
  actor_user_id: string | null;
  action: string;
  object_type: string;
  object_id: string;
  timestamp: string;
  previous_hash: string;
  entry_hash: string;
}

export interface AttachmentPublic {
  id: string;
  original_filename: string;
  detected_mime_type: string;
  file_size_bytes: number;
  sha256_hash: string;
  created_at: string;
}

export interface StatusHistoryPublic {
  id: string;
  from_status: string | null;
  to_status: string;
  public_note: string | null;
  created_at: string;
}

export interface InfoRequestPublic {
  id: string;
  question_text: string;
  is_resolved: boolean;
  created_at: string;
}

export interface ComplaintResponsePublic {
  id: string;
  info_request_id: string | null;
  response_text: string;
  created_at: string;
}

export interface ComplaintSummary {
  id: string;
  reference_number: string;
  category: string;
  district: string;
  status: ComplaintStatus;
  amount_lost: string | null;
  public_status_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface ComplaintDetail extends ComplaintSummary {
  complainant_name: string;
  complainant_phone: string;
  complainant_email: string;
  address: string;
  state: string;
  incident_datetime: string;
  incident_description: string;
  transaction_id: string | null;
  bank_name: string | null;
  account_or_upi: string | null;
  suspected_identifiers: string | null;
  attachments: AttachmentPublic[];
  status_history: StatusHistoryPublic[];
  information_requests: InfoRequestPublic[];
  responses: ComplaintResponsePublic[];
}

export interface ComplainantDashboardData {
  total_submitted: number;
  awaiting_review: number;
  info_required: number;
  under_review: number;
  recent_complaints: ComplaintSummary[];
}

export interface PoliceQueueItem {
  id: string;
  reference_number: string;
  complainant_name: string;
  category: string;
  district: string;
  amount_lost: string | null;
  status: ComplaintStatus;
  assigned_reviewer_id: string | null;
  is_accepted_decision: boolean;
  created_at: string;
  updated_at: string;
}

export interface PoliceQueueResponse {
  items: PoliceQueueItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface InternalNoteItem {
  id: string;
  author_user_id: string;
  note_text: string;
  created_at: string;
}

export interface LinkedCaseSummary {
  id: string;
  case_number: string;
  status: string;
  created_by_user_id: string;
  created_at: string;
}

export interface PoliceComplaintDetail extends ComplaintDetail {
  assigned_reviewer_id: string | null;
  is_accepted_decision: boolean;
  decision_reason: string | null;
  internal_notes: InternalNoteItem[];
  linked_case: LinkedCaseSummary | null;
}

// --- Phase 4: Cases & Evidence ---

export type CaseStatus =
  | "OPEN"
  | "UNDER_INVESTIGATION"
  | "EVIDENCE_COLLECTION"
  | "ANALYSIS_PENDING"
  | "ON_HOLD"
  | "CLOSED";

export const CASE_STATUS_OPTIONS: CaseStatus[] = [
  "OPEN",
  "UNDER_INVESTIGATION",
  "EVIDENCE_COLLECTION",
  "ANALYSIS_PENDING",
  "ON_HOLD",
  "CLOSED",
];

export type EvidenceCategory = "TELECOM" | "FINANCIAL" | "DIGITAL";

export const EVIDENCE_TYPES_BY_CATEGORY: Record<EvidenceCategory, string[]> = {
  TELECOM: ["CDR", "IPDR", "CAF", "Subscriber Details", "Tower / Location Records"],
  FINANCIAL: [
    "Bank Statements",
    "UPI Transaction Records",
    "Payment Receipts",
    "Wallet Transaction Records",
    "Beneficiary / Account Details",
  ],
  DIGITAL: [
    "Screenshots",
    "Email Files",
    "Chat Exports",
    "PDF Documents",
    "Text Files",
    "Other Supporting Documents",
  ],
};

export interface CaseAssignmentItem {
  id: string;
  io_user_id: string;
  io_full_name: string;
  io_email: string;
  assigned_by_user_id: string;
  assignment_reason: string | null;
  is_active: boolean;
  assigned_at: string;
  unassigned_at: string | null;
  unassigned_reason: string | null;
}

export interface CaseListItem {
  id: string;
  case_number: string;
  origin_complaint_id: string;
  origin_complaint_ref: string;
  title: string;
  category: string;
  district: string;
  status: CaseStatus;
  assigned_io_names: string[];
  created_at: string;
  updated_at: string;
}

export interface CaseListResponse {
  items: CaseListItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface CaseDashboardData {
  total_assigned: number;
  newly_assigned: number;
  under_investigation: number;
  awaiting_evidence: number;
  requiring_attention: number;
  recent_cases: CaseListItem[];
}

export interface CaseStatusHistoryItem {
  id: string;
  from_status: string | null;
  to_status: string;
  reason: string | null;
  changed_by_user_id: string;
  created_at: string;
}

export interface CaseInvestigationNoteItem {
  id: string;
  author_user_id: string;
  author_name: string;
  category: string | null;
  note_text: string;
  created_at: string;
}

export interface CaseDetailData {
  id: string;
  case_number: string;
  origin_complaint_id: string;
  origin_complaint_ref: string;
  origin_complaint_summary: string;
  title: string;
  category: string;
  district: string;
  status: CaseStatus;
  status_reason: string | null;
  created_by_user_id: string;
  created_at: string;
  updated_at: string;
  assignments: CaseAssignmentItem[];
  status_history: CaseStatusHistoryItem[];
  investigation_notes: CaseInvestigationNoteItem[];
  evidence_count: number;
}

export interface EvidenceListItem {
  id: string;
  evidence_number: string;
  case_id: string;
  title: string;
  category: EvidenceCategory;
  evidence_type: string;
  source_organization: string;
  source_reference_number: string | null;
  original_filename: string;
  detected_mime_type: string;
  file_size_bytes: number;
  original_sha256: string;
  review_status: "PENDING_REVIEW" | "REVIEWED" | "REQUIRES_FOLLOW_UP";
  reviewed_by_user_id: string | null;
  review_note: string | null;
  reviewed_at: string | null;
  date_received: string;
  created_at: string;
}

export interface EvidenceIntegrityCheckItem {
  id: string;
  checked_by_user_id: string;
  expected_sha256: string;
  computed_sha256: string | null;
  result: "VERIFIED" | "INTEGRITY_MISMATCH" | "MISSING_FILE";
  status: "VERIFIED" | "INTEGRITY_MISMATCH" | "VERIFICATION_UNAVAILABLE";
  current_sha256: string | null;
  explanation: string;
  remarks: string | null;
  checked_at: string;
}

export interface EvidenceChainEventItem {
  id: string;
  evidence_id: string;
  case_id: string;
  event_type: string;
  actor_user_id: string;
  source_officer_id: string | null;
  destination_officer_id: string | null;
  action_description: string;
  reason: string | null;
  sha256_snapshot: string | null;
  created_at: string;
}

export interface EvidenceWorkingCopyItem {
  id: string;
  evidence_id: string;
  created_by_user_id: string;
  purpose: string;
  working_sha256: string;
  created_at: string;
}

export interface EvidenceTransferItem {
  id: string;
  evidence_id: string;
  from_officer_id: string;
  to_officer_id: string;
  reason: string;
  status: "PENDING_ACKNOWLEDGEMENT" | "ACKNOWLEDGED";
  initiated_at: string;
  acknowledged_at: string | null;
  acknowledgement_remarks: string | null;
}

export interface EvidenceDetailData extends EvidenceListItem {
  description: string;
  coverage_start: string | null;
  coverage_end: string | null;
  receiving_officer_name: string;
  remarks: string | null;
  uploaded_by_user_id: string;
  integrity_checks: EvidenceIntegrityCheckItem[];
  working_copies: EvidenceWorkingCopyItem[];
  transfers: EvidenceTransferItem[];
}

export interface AdminCaseItem {
  id: string;
  case_number: string;
  title: string;
  category: string;
  district: string;
  status: string;
  created_at: string;
  assignments: CaseAssignmentItem[];
}

// --- Phase 5: Parsing & Normalisation ---

export type ParserType = "CDR" | "IPDR" | "CAF" | "BANK" | "UPI" | "TOWER";
export const PARSER_TYPES: ParserType[] = ["CDR", "IPDR", "CAF", "BANK", "UPI", "TOWER"];

export interface MappingPreviewData {
  evidence_id: string;
  format_name: string;
  requires_ocr_review: boolean;
  parser_type: string;
  source_headers: string[];
  proposed_mapping: Record<string, string>;
  ambiguous_fields: Record<string, string[]>;
  missing_required_fields: string[];
  is_ready: boolean;
  sample_rows: Record<string, string>[];
}

export interface ProcessingRunData {
  id: string;
  case_id: string;
  evidence_id: string;
  parser_type: string;
  parser_name: string;
  parser_version: string;
  input_sha256: string;
  status: "QUEUED" | "RUNNING" | "COMPLETED" | "FAILED" | "CANCELLED";
  total_rows: number;
  valid_rows: number;
  warning_rows: number;
  quarantined_rows: number;
  duplicate_rows: number;
  error_message: string | null;
  output_summary: Record<string, unknown> | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface NormalizedEventData {
  id: string;
  source_row_number: number;
  source_page_number: number | null;
  source_record_id: string | null;
  validation_status: string;
  warning_messages: string[];
  original_timestamp_raw: string | null;
  normalized_timestamp_utc: string | null;
  timestamp_uncertain: boolean;
  timezone_assumption: string | null;
  primary_identifier_raw: string | null;
  primary_identifier_norm: string | null;
  secondary_identifier_raw: string | null;
  secondary_identifier_norm: string | null;
  amount_raw: string | null;
  amount_decimal: string | null;
  currency: string | null;
  ip_address_raw: string | null;
  ip_address_norm: string | null;
  source_port: number | null;
}

export interface RejectedRowData {
  id: string;
  source_row_number: number;
  original_row_data: Record<string, string>;
  validation_errors: string[];
  warning_messages: string[];
  review_status: string;
  review_note: string | null;
}

export interface DuplicateCandidateData {
  id: string;
  event_id: string;
  matched_event_id: string;
  duplicate_kind: string;
  matching_basis: string;
  fingerprint: string;
  review_status: string;
}

export interface CoverageManifestData {
  id: string;
  parser_version: string;
  observed_start: string | null;
  observed_end: string | null;
  coverage_classification: string;
  total_rows: number;
  valid_rows: number;
  warning_rows: number;
  quarantined_rows: number;
  duplicate_rows: number;
  missing_required_fields: string[];
  detected_gaps: { gap_start: string; gap_end: string; duration_hours: number; basis: string }[];
  notes: string | null;
}

// --- Phase 6: Investigation Intelligence Engine ---

export interface IntelEntityData {
  id: string;
  entity_type: string;
  canonical_value: string;
  display_name: string;
  confidence_category: string;
  source_event_ids: string[];
}

export interface TamilNameTwinCandidateData {
  source_entity_id: string;
  target_entity_id: string;
  source_display_name: string;
  target_display_name: string;
  source_original_name: string;
  target_original_name: string;
  left_normalized: string;
  right_normalized: string;
  left_transliteration: string;
  right_transliteration: string;
  score: number;
  category: "STRONG_CANDIDATE" | "POSSIBLE_CANDIDATE" | "WEAK_CANDIDATE";
  character_similarity: number;
  token_similarity: number;
  phonetic_similarity: number;
  matching_reasons: string[];
  source_event_ids: string[];
  source_evidence_ids: string[];
  label: "UNVERIFIED IDENTITY CANDIDATE";
}

export interface TamilNameTwinsData {
  case_id: string;
  available: boolean;
  matcher_version: string;
  top_k: number;
  minimum_score: number;
  names_examined: number;
  entities_examined: number;
  candidate_count: number;
  candidate_set_truncated: boolean;
  candidates: TamilNameTwinCandidateData[];
  message: string | null;
}

export interface ScamTypologySourceRefData { kind: string; id: string }

export interface ScamTypologyIndicatorData {
  key: string;
  label: string;
  points: number;
  basis: string;
  source_refs: ScamTypologySourceRefData[];
}

export interface ScamTypologySuggestionData {
  typology_key: string;
  label: string;
  description: string;
  score: number;
  classification: "STRONG" | "POSSIBLE" | "WEAK";
  indicators: ScamTypologyIndicatorData[];
  missing_indicators: string[];
  contradictory_indicators: string[];
  supporting_event_ids: string[];
  supporting_evidence_ids: string[];
  source_refs: ScamTypologySourceRefData[];
  explanation: string;
}

export interface ScamTypologyResultsData {
  case_id: string;
  available: boolean;
  model_version: string;
  taxonomy_version: string;
  classification_fingerprint: string;
  top_k: number;
  typology_count: number;
  suggestions: ScamTypologySuggestionData[];
  message: string | null;
}

export type ScamTypologyReviewDecision = "supported_for_review" | "not_supported" | "needs_more_information";

export interface ScamTypologyReviewHistoryData {
  id: string;
  decision_number: number;
  case_id: string;
  classification_fingerprint: string;
  typology_key: string;
  decision: ScamTypologyReviewDecision;
  rationale: string | null;
  investigator_user_id: string;
  created_at: string;
  model_version: string;
  taxonomy_version: string;
  classification_score: number;
  source_event_ids: string[];
  source_evidence_ids: string[];
}

export interface IntelIdentityWindowData {
  id: string;
  identifier_type: string;
  identifier_value: string;
  holder_name: string;
  valid_from: string | null;
  valid_to: string | null;
  is_reissued_conflict: boolean;
  conflict_note: string | null;
  confidence_category: string;
}

export interface IntelRelationshipData {
  id: string;
  source_entity_id: string;
  target_entity_id: string;
  relationship_type: string;
  confidence_category: string;
  match_score: string | null;
  is_inferred: boolean;
  review_status: string;
  explanation: string;
  limitations: string | null;
}

export interface IntelCorrelationData {
  id: string;
  correlation_type: string;
  title: string;
  explanation: string;
  attribution_grade: string;
  limitations: string | null;
  is_timezone_uncertain: boolean;
  source_event_ids: string[];
}

export interface IntelPatternData {
  id: string;
  pattern_type: string;
  title: string;
  explanation: string;
  alternative_explanations: string | null;
  limitations: string | null;
  severity_hint: string;
  triggering_event_ids: string[];
}

export interface IntelGuidanceData {
  id: string;
  title: string;
  reason: string;
  suggested_action: string;
  missing_or_uncertain: string;
  priority: "LOW" | "MEDIUM" | "HIGH";
  status: "OPEN" | "ACKNOWLEDGED" | "COMPLETED" | "DISMISSED";
}

export interface EvidenceGraphNode {
  id: string;
  entity_type: string;
  label: string;
  canonical_value: string;
  confidence_category: string;
  source_event_ids: string[];
  position: { x: number; y: number };
}

export interface EvidenceGraphEdge {
  id: string;
  source: string;
  target: string;
  relationship_type: string;
  confidence_category: string;
  is_inferred: boolean;
  review_status: string;
  explanation: string;
  limitations: string | null;
}

export interface EvidenceGraphData {
  case_id: string;
  node_count: number;
  edge_count: number;
  nodes: EvidenceGraphNode[];
  edges: EvidenceGraphEdge[];
}

export interface FlowSageNodeReferenceData {
  node_id: string;
  entity_type: string | null;
}

export interface FlowSageLeadData {
  source: FlowSageNodeReferenceData;
  target: FlowSageNodeReferenceData;
  relationship_score: number;
  evidence_provenance: {
    source_event_ids: string[];
    source_evidence_ids: string[];
  };
  explanation: string;
}

export interface FlowSageSuggestionsData {
  available: boolean;
  case_id: string;
  model_version: string | null;
  feature_schema_version: string | null;
  graph_snapshot_ref: string | null;
  candidate_count: number;
  candidates_scored: number;
  top_k: number;
  leads: FlowSageLeadData[];
  message: string | null;
  is_unverified_lead: boolean;
}

export interface LeadRankingNodeReferenceData {
  node_id: string;
  entity_type: string | null;
}

export interface LeadRankingContributionData {
  feature_index: number;
  feature_name: string;
  display_name: string;
  feature_value: number;
  shap_contribution: number;
}

export interface LeadRankingExplanationData {
  contribution_space: string;
  expected_value: number;
  raw_model_output: number;
  additivity_verified: boolean;
  positive_contributions: LeadRankingContributionData[];
  negative_contributions: LeadRankingContributionData[];
}

export interface LeadRankingSuggestionData {
  lead_fingerprint: string;
  source: LeadRankingNodeReferenceData;
  target: LeadRankingNodeReferenceData;
  relevance_score: number;
  evidence_provenance: { source_event_ids: string[]; source_evidence_ids: string[] };
  explanation: LeadRankingExplanationData;
  label: "UNVERIFIED INVESTIGATIVE LEAD";
}

export interface LeadRankingSuggestionsData {
  available: boolean;
  case_id: string;
  model_version: string | null;
  model_artifact_sha256: string | null;
  feature_schema_version: string | null;
  graph_snapshot_ref: string | null;
  candidate_count: number;
  candidates_scored: number;
  candidate_set_truncated: boolean;
  top_k: number;
  suggestions: LeadRankingSuggestionData[];
  message: string | null;
}

export type LeadDisposition = "investigating" | "useful" | "not_actionable" | "deferred";

export interface LeadDispositionHistoryData {
  id: string;
  decision_number: number;
  case_id: string;
  lead_fingerprint: string;
  source_node_ref: string;
  target_node_ref: string;
  disposition: LeadDisposition;
  rationale: string | null;
  investigator_user_id: string;
  created_at: string;
  model_version: string;
  model_artifact_sha256: string;
  feature_schema_version: string;
  graph_snapshot_ref: string;
  model_score: number;
  explanation_snapshot: LeadRankingExplanationData;
  source_event_ids: string[];
  source_evidence_ids: string[];
}

export interface UnifiedModelStatusData {
  available: boolean;
  model_version: string | null;
  feature_schema_version: string | null;
  model_artifact_sha256: string | null;
  graph_snapshot_ref: string | null;
  message: string | null;
}

export interface UnifiedLeadData {
  lead_fingerprint: string;
  source: LeadRankingNodeReferenceData;
  target: LeadRankingNodeReferenceData;
  fused_score: number;
  flow_sage_score: number | null;
  lead_ranking_score: number | null;
  agreement_status: "AGREEMENT" | "SCORE_DISAGREEMENT" | "FLOW_SAGE_ONLY" | "LEAD_RANKER_ONLY";
  flow_sage_explanation: string | null;
  lead_ranking_explanation: LeadRankingExplanationData | null;
  flow_sage_provenance: { source_event_ids: string[]; source_evidence_ids: string[] };
  lead_ranking_provenance: { source_event_ids: string[]; source_evidence_ids: string[] };
  evidence_provenance: { source_event_ids: string[]; source_evidence_ids: string[] };
  label: "UNVERIFIED INVESTIGATIVE LEAD";
}

export interface UnifiedIntelligenceSuggestionsData {
  available: boolean;
  case_id: string;
  top_k: number;
  fusion_weights: {
    flow_sage: number;
    lead_ranking: number;
    score_disagreement_threshold: number;
  };
  graph_snapshots_match: boolean | null;
  flow_sage: UnifiedModelStatusData;
  lead_ranking: UnifiedModelStatusData;
  suggestions: UnifiedLeadData[];
}

export interface BehaviourShiftData {
  case_id: string;
  model_version: string;
  observations: number;
  timed_observations: number;
  untimed_observations: number;
  suggestions: { subject_ref: string; severity: string; baseline: Record<string, unknown> | null;
    recent: Record<string, unknown> | null; indicators: { kind: string; explanation: string; [key: string]: unknown }[];
    timestamps: string[]; source_event_ids: string[]; source_evidence_ids: string[]; limitations: string[] }[];
}

export interface GapPredictorData {
  case_id: string;
  model_version: string;
  evidence_count: number;
  event_count: number;
  suggestions: { gap_type: string; status: string; priority: string; title: string; why_it_matters: string;
    source_evidence_ids: string[]; source_event_ids: string[]; entity_refs: string[]; details: Record<string, unknown> }[];
  limitations: string[];
}

export interface MoFingerprintFeatureData {
  key: string;
  value: string;
  label: string;
  weight: number;
  source_event_ids: string[];
  source_evidence_ids: string[];
  source_refs: { kind: string; id: string }[];
}

export interface MoFingerprintSuggestionsData {
  source_case_id: string;
  source_case_number: string;
  source_fingerprint: string;
  fingerprint_version: string;
  similarity_version: string;
  source_completeness: string;
  source_feature_count: number;
  source_features: MoFingerprintFeatureData[];
  authorized_case_count: number;
  candidate_set_truncated: boolean;
  top_k: number;
  minimum_score: number;
  candidates: {
    case_id: string;
    case_number: string;
    fingerprint: string;
    fingerprint_version: string;
    completeness: string;
    score: number;
    classification: "STRONG" | "POSSIBLE" | "WEAK";
    shared_feature_count: number;
    comparable_feature_count: number;
    feature_match: number;
    scope_coverage: number;
    shared_indicators: {
      key: string;
      label: string;
      source_value: string;
      candidate_value: string;
      similarity: number;
      source_refs: { kind: string; id: string }[];
      candidate_refs: { kind: string; id: string }[];
    }[];
    differences: { key: string; label: string; source_value: string; candidate_value: string; source_refs: { kind: string; id: string }[]; candidate_refs: { kind: string; id: string }[] }[];
    not_comparable_missing_features: { key: string; available_in_case_id: string; label: string; value: string; source_refs: { kind: string; id: string }[]; candidate_refs: { kind: string; id: string }[] }[];
    evolving_pattern_signal: boolean;
    evolving_pattern_explanation: string | null;
    explanation: string;
  }[];
  message: string | null;
}

// --- Phase 7: APCI Proof-Carrying Claims ---

export type RobustnessClass = "ROBUST" | "FRAGILE" | "BLOCKED";

export interface ClaimSummaryData {
  id: string;
  case_id: string;
  title: string;
  claim_statement: string;
  claim_category: string;
  claim_type: string;
  robustness: RobustnessClass;
  robustness_explanation: string;
  semantic_ceiling_violated: boolean;
  current_version: number;
  created_at: string;
  updated_at: string;
}

export interface ClaimEvidenceLinkData {
  id: string;
  evidence_id: string;
  evidence_sha256: string;
  source_row_number: number | null;
  source_page_number: number | null;
  provenance_note: string;
}

export interface ClaimAssumptionData {
  id: string;
  description: string;
  category: string;
  reason_required: string;
  status: "UNRESOLVED" | "SUPPORTED" | "REJECTED" | "NOT_APPLICABLE";
  is_critical: boolean;
  impact_if_false: string;
  evidence_needed_to_resolve: string;
  history: {
    id: string;
    from_status: string;
    to_status: string;
    rationale: string;
    changed_at: string;
  }[];
}

export interface InterpretationSweepData {
  id: string;
  claim_version: number;
  resulting_robustness: RobustnessClass;
  computation_version: string;
  scope_note: string;
  scenarios: {
    id: string;
    scenario_key: string;
    scenario_description: string;
    assumption_tested: string;
    claim_survives: boolean;
    outcome_summary: string;
  }[];
}

export interface ClaimDetailData extends ClaimSummaryData {
  proposed_statement: string;
  semantic_ceiling_statement: string;
  coverage_limitations: string | null;
  alternative_interpretations: string[];
  evidence_links: ClaimEvidenceLinkData[];
  assumptions: ClaimAssumptionData[];
  counter_evidence: {
    id: string;
    counter_type: string;
    title: string;
    description: string;
    severity: string;
  }[];
  sweeps: InterpretationSweepData[];
  versions: {
    id: string;
    version_number: number;
    robustness: RobustnessClass;
    change_reason: string;
    output_hash: string;
    created_at: string;
  }[];
  verifications: {
    id: string;
    claim_version: number;
    verification_passed: boolean;
    output_hash: string;
    executed_at: string;
  }[];
}

export interface AuvEvaluationData {
  id: string;
  request_title: string;
  suggested_evidence_request: string;
  assumption_category: string;
  auv_score: number;
  priority: "HIGH" | "MEDIUM" | "LOW";
  resolves_blocking_issue: boolean;
  explanation: string;
  formula_used: string;
}

// --- Phase 8: Local AI Investigation Assistant ---

export interface GroundedFindingData {
  finding_type: string;
  title: string;
  summary: string;
  robustness: RobustnessClass | null;
  assumptions: string[];
  counter_evidence: string[];
  limitations: string | null;
  next_step: string | null;
  evidence_refs: {
    evidence_id: string;
    evidence_number: string;
    sha256: string;
    row_number: number | null;
    provenance: string;
  }[];
  claim_id: string | null;
}

export interface AssistantMessageData {
  id: string;
  conversation_id: string;
  role: "USER" | "ASSISTANT";
  content: string;
  intent: string | null;
  tools_executed: string[];
  structured_findings: GroundedFindingData[];
  evidence_refs: {
    evidence_id: string;
    evidence_number: string;
    sha256: string;
  }[];
  claim_refs: {
    claim_id: string;
    title: string;
    robustness: RobustnessClass | null;
  }[];
  created_at: string;
}

export interface AssistantConversationSummaryData {
  id: string;
  case_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface AssistantConversationDetailData extends AssistantConversationSummaryData {
  messages: AssistantMessageData[];
}

// --- Phase 9: Investigation Reports ---

export type ReportType =
  | "INVESTIGATION_SUMMARY"
  | "DIGITAL_EVIDENCE_ANALYSIS"
  | "APCI_INTELLIGENCE";

export interface ReportSummaryData {
  id: string;
  case_id: string;
  report_type: ReportType;
  report_reference: string;
  version_number: number;
  generated_by_name: string;
  report_status: string;
  file_sha256: string;
  file_size_bytes: number;
  report_metadata: {
    warnings?: string[];
    evidence_count?: number;
    claims_count?: number;
  };
  generated_at: string;
}

export interface ReportDetailData extends ReportSummaryData {
  content_snapshot: Record<string, unknown>;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(`/api/v1${path}`, {
    ...options,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(options.headers ?? {}),
    },
  });

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : "Request failed.";
    throw new ApiError(res.status, detail);
  }
  return data as T;
}

export async function apiUpload<T>(path: string, formData: FormData): Promise<T> {
  const res = await fetch(`/api/v1${path}`, {
    method: "POST",
    credentials: "include",
    body: formData,
  });

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : "File upload failed.";
    throw new ApiError(res.status, detail);
  }
  return data as T;
}
