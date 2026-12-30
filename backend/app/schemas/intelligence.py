import uuid
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field


class RunIntelligenceRequest(BaseModel):
    name_threshold: float = Field(default=72.0, ge=50.0, le=100.0)
    time_window_minutes: int = Field(default=60, ge=1, le=1440)
    repeat_contact_threshold: int = Field(default=2, ge=2, le=100)


class AnalysisRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    module_name: str
    status: str
    config_snapshot: dict
    summary: dict
    created_at: datetime


class AnalysisRunResultsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    module_name: str
    status: str
    result_snapshot: dict
    created_at: datetime


class TamilNameTwinCandidateResponse(BaseModel):
    source_entity_id: uuid.UUID
    target_entity_id: uuid.UUID
    source_display_name: str
    target_display_name: str
    source_original_name: str
    target_original_name: str
    left_normalized: str
    right_normalized: str
    left_transliteration: str
    right_transliteration: str
    score: float = Field(ge=0.0, le=100.0)
    category: str = Field(pattern="^(STRONG_CANDIDATE|POSSIBLE_CANDIDATE|WEAK_CANDIDATE)$")
    character_similarity: float = Field(ge=0.0, le=100.0)
    token_similarity: float = Field(ge=0.0, le=100.0)
    phonetic_similarity: float = Field(ge=0.0, le=100.0)
    matching_reasons: list[str]
    source_event_ids: list[str]
    source_evidence_ids: list[str]
    label: str = "UNVERIFIED IDENTITY CANDIDATE"


class TamilNameTwinsResponse(BaseModel):
    case_id: uuid.UUID
    available: bool
    matcher_version: str
    top_k: int = Field(ge=1, le=50)
    minimum_score: float = Field(ge=0.0, le=100.0)
    names_examined: int = Field(ge=0)
    entities_examined: int = Field(ge=0)
    candidate_count: int = Field(ge=0)
    candidate_set_truncated: bool
    candidates: list[TamilNameTwinCandidateResponse]
    message: str | None = None


class ScamTypologySourceRefResponse(BaseModel):
    kind: str = Field(pattern="^(COMPLAINT|EVIDENCE|EVENT|INTEL_PATTERN|CORRELATION|RELATIONSHIP)$")
    id: str


class ScamTypologyIndicatorResponse(BaseModel):
    key: str
    label: str
    points: float = Field(ge=0.0, le=100.0)
    basis: str
    source_refs: list[ScamTypologySourceRefResponse]


class ScamTypologySuggestionResponse(BaseModel):
    typology_key: str
    label: str
    description: str
    score: float = Field(ge=0.0, le=100.0)
    classification: str = Field(pattern="^(STRONG|POSSIBLE|WEAK)$")
    indicators: list[ScamTypologyIndicatorResponse]
    missing_indicators: list[str]
    contradictory_indicators: list[str]
    supporting_event_ids: list[str]
    supporting_evidence_ids: list[str]
    source_refs: list[ScamTypologySourceRefResponse]
    explanation: str


class ScamTypologyResultsResponse(BaseModel):
    case_id: uuid.UUID
    available: bool
    model_version: str
    taxonomy_version: str
    classification_fingerprint: str = Field(pattern="^[0-9a-f]{64}$")
    top_k: int = Field(ge=1, le=8)
    typology_count: int = Field(ge=1)
    suggestions: list[ScamTypologySuggestionResponse]
    message: str | None = None


class ScamTypologyReviewRequest(BaseModel):
    classification_fingerprint: str = Field(pattern="^[0-9a-f]{64}$")
    typology_key: str = Field(min_length=1, max_length=80)
    model_version: str = Field(min_length=1, max_length=100)
    taxonomy_version: str = Field(min_length=1, max_length=100)
    decision: str = Field(pattern="^(supported_for_review|not_supported|needs_more_information)$")
    rationale: str | None = Field(default=None, max_length=1000)


class ScamTypologyReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    decision_number: int
    case_id: uuid.UUID
    classification_fingerprint: str
    typology_key: str
    decision: str
    rationale: str | None
    investigator_user_id: uuid.UUID
    created_at: datetime
    model_version: str
    taxonomy_version: str
    classification_score: float
    source_event_ids: list[str]
    source_evidence_ids: list[str]


class MoFingerprintFeatureResponse(BaseModel):
    key: str
    value: str
    label: str
    weight: float
    source_event_ids: list[str]
    source_evidence_ids: list[str]
    source_refs: list[ScamTypologySourceRefResponse]


class MoSharedIndicatorResponse(BaseModel):
    key: str
    label: str
    source_value: str
    candidate_value: str
    similarity: float = Field(ge=0.0, le=1.0)
    source_refs: list[ScamTypologySourceRefResponse]
    candidate_refs: list[ScamTypologySourceRefResponse]


class MoFeatureDifferenceResponse(BaseModel):
    key: str
    label: str
    source_value: str
    candidate_value: str
    source_refs: list[ScamTypologySourceRefResponse]
    candidate_refs: list[ScamTypologySourceRefResponse]


class MoMissingFeatureResponse(BaseModel):
    key: str
    available_in_case_id: uuid.UUID
    label: str
    value: str
    source_refs: list[ScamTypologySourceRefResponse]
    candidate_refs: list[ScamTypologySourceRefResponse]


class MoSimilarCaseResponse(BaseModel):
    case_id: uuid.UUID
    case_number: str
    fingerprint: str
    fingerprint_version: str
    completeness: str
    score: float = Field(ge=0.0, le=100.0)
    classification: str = Field(pattern="^(STRONG|POSSIBLE|WEAK)$")
    shared_feature_count: int = Field(ge=0)
    comparable_feature_count: int = Field(ge=0)
    feature_match: float = Field(ge=0.0, le=1.0)
    scope_coverage: float = Field(ge=0.0, le=1.0)
    shared_indicators: list[MoSharedIndicatorResponse]
    differences: list[MoFeatureDifferenceResponse]
    not_comparable_missing_features: list[MoMissingFeatureResponse]
    evolving_pattern_signal: bool
    evolving_pattern_explanation: str | None
    explanation: str


class MoFingerprintSuggestionsResponse(BaseModel):
    source_case_id: uuid.UUID
    source_case_number: str
    source_fingerprint: str
    fingerprint_version: str
    similarity_version: str
    source_completeness: str
    source_feature_count: int = Field(ge=0)
    source_features: list[MoFingerprintFeatureResponse]
    authorized_case_count: int = Field(ge=1)
    candidate_set_truncated: bool
    top_k: int = Field(ge=1, le=20)
    minimum_score: float = Field(ge=0.0, le=100.0)
    candidates: list[MoSimilarCaseResponse]
    message: str | None = None


class IntelEntityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    entity_type: str
    canonical_value: str
    display_name: str
    confidence_category: str
    source_event_ids: list[str]
    metadata_json: dict


class IntelIdentityWindowResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    identifier_type: str
    identifier_value: str
    holder_entity_id: uuid.UUID
    holder_name: str
    valid_from: datetime | None
    valid_to: datetime | None
    is_reissued_conflict: bool
    conflict_note: str | None
    confidence_category: str
    source_event_id: uuid.UUID
    source_evidence_id: uuid.UUID


class IntelRelationshipResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_entity_id: uuid.UUID
    target_entity_id: uuid.UUID
    relationship_type: str
    confidence_category: str
    match_score: Decimal | None
    is_inferred: bool
    review_status: str
    explanation: str
    limitations: str | None
    source_event_ids: list[str]
    source_evidence_ids: list[str]


class IntelRelationshipReviewHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    decision_number: int
    relationship_fingerprint: str
    relationship_type: str
    source_entity_key: str
    target_entity_key: str
    review_status: str
    reviewed_by_user_id: uuid.UUID | None
    rationale: str | None
    created_at: datetime


class IntelGuidanceStatusHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    decision_number: int
    guidance_fingerprint: str
    source_guidance_id: uuid.UUID | None
    status: str
    reviewed_by_user_id: uuid.UUID | None
    rationale: str | None
    migration_backfill: bool
    created_at: datetime


class ReviewRelationshipRequest(BaseModel):
    review_status: str = Field(pattern="^(CONFIRMED_BY_IO|REJECTED_BY_IO)$")
    rationale: str | None = Field(default=None, max_length=1000)


class IntelCorrelationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    correlation_type: str
    title: str
    explanation: str
    attribution_grade: str
    limitations: str | None
    time_window_minutes: int | None
    is_timezone_uncertain: bool
    source_event_ids: list[str]
    source_evidence_ids: list[str]
    metadata_json: dict


class IntelPatternResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pattern_type: str
    title: str
    explanation: str
    alternative_explanations: str | None
    limitations: str | None
    severity_hint: str
    threshold_config: dict
    triggering_event_ids: list[str]
    source_evidence_ids: list[str]


class IntelGuidanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    reason: str
    suggested_action: str
    missing_or_uncertain: str
    priority: str
    status: str
    entity_refs: list[str]
    evidence_refs: list[str]
    created_at: datetime


class UpdateGuidanceStatusRequest(BaseModel):
    status: str = Field(pattern="^(OPEN|ACKNOWLEDGED|COMPLETED|DISMISSED)$")


class FlowSageNodeReferenceResponse(BaseModel):
    node_id: str
    entity_type: str | None


class FlowSageEvidenceProvenanceResponse(BaseModel):
    source_event_ids: list[str]
    source_evidence_ids: list[str]


class FlowSageLeadResponse(BaseModel):
    source: FlowSageNodeReferenceResponse
    target: FlowSageNodeReferenceResponse
    relationship_score: float = Field(ge=0.0, le=1.0)
    evidence_provenance: FlowSageEvidenceProvenanceResponse
    explanation: str


class FlowSageSuggestionsResponse(BaseModel):
    available: bool
    case_id: uuid.UUID
    model_version: str | None = None
    feature_schema_version: str | None = None
    graph_snapshot_ref: str | None = None
    candidate_count: int = Field(default=0, ge=0)
    candidates_scored: int = Field(default=0, ge=0)
    top_k: int = Field(ge=1, le=50)
    leads: list[FlowSageLeadResponse] = Field(default_factory=list)
    message: str | None = None
    is_unverified_lead: bool = True


class LeadRankingNodeReferenceResponse(BaseModel):
    node_id: str
    entity_type: str | None


class LeadRankingEvidenceProvenanceResponse(BaseModel):
    source_event_ids: list[str]
    source_evidence_ids: list[str]


class LeadRankingContributionResponse(BaseModel):
    feature_index: int = Field(ge=0)
    feature_name: str
    display_name: str
    feature_value: float
    shap_contribution: float


class LeadRankingExplanationResponse(BaseModel):
    contribution_space: str
    expected_value: float
    raw_model_output: float
    additivity_verified: bool
    positive_contributions: list[LeadRankingContributionResponse]
    negative_contributions: list[LeadRankingContributionResponse]


class LeadRankingSuggestionResponse(BaseModel):
    lead_fingerprint: str
    source: LeadRankingNodeReferenceResponse
    target: LeadRankingNodeReferenceResponse
    relevance_score: float = Field(ge=0.0, le=1.0)
    evidence_provenance: LeadRankingEvidenceProvenanceResponse
    explanation: LeadRankingExplanationResponse
    label: str = "UNVERIFIED INVESTIGATIVE LEAD"


class LeadRankingSuggestionsResponse(BaseModel):
    available: bool
    case_id: uuid.UUID
    model_version: str | None = None
    model_artifact_sha256: str | None = None
    feature_schema_version: str | None = None
    graph_snapshot_ref: str | None = None
    candidate_count: int = Field(default=0, ge=0)
    candidates_scored: int = Field(default=0, ge=0)
    candidate_set_truncated: bool = False
    top_k: int = Field(ge=1, le=50)
    suggestions: list[LeadRankingSuggestionResponse] = Field(default_factory=list)
    message: str | None = None


class LeadDispositionRequest(BaseModel):
    source_node_ref: str = Field(min_length=1, max_length=320)
    target_node_ref: str = Field(min_length=1, max_length=320)
    lead_fingerprint: str = Field(pattern="^[0-9a-f]{64}$")
    graph_snapshot_ref: str = Field(pattern="^sha256:[0-9a-f]{64}$")
    model_version: str = Field(min_length=1, max_length=80)
    model_artifact_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    feature_schema_version: str = Field(min_length=1, max_length=80)
    disposition: str = Field(pattern="^(investigating|useful|not_actionable|deferred)$")
    rationale: str | None = Field(default=None, max_length=4000)


class LeadDispositionHistoryResponse(BaseModel):
    id: uuid.UUID
    decision_number: int
    case_id: uuid.UUID
    lead_fingerprint: str
    source_node_ref: str
    target_node_ref: str
    disposition: str
    rationale: str | None
    investigator_user_id: uuid.UUID
    created_at: datetime
    model_version: str
    model_artifact_sha256: str
    feature_schema_version: str
    graph_snapshot_ref: str
    model_score: float
    explanation_snapshot: dict
    source_event_ids: list[str]
    source_evidence_ids: list[str]


class FusionWeightsResponse(BaseModel):
    flow_sage: float
    lead_ranking: float
    score_disagreement_threshold: float


class FusionModelStatusResponse(BaseModel):
    available: bool
    model_version: str | None = None
    feature_schema_version: str | None = None
    model_artifact_sha256: str | None = None
    graph_snapshot_ref: str | None = None
    message: str | None = None


class UnifiedLeadProvenanceResponse(BaseModel):
    source_event_ids: list[str]
    source_evidence_ids: list[str]


class UnifiedLeadResponse(BaseModel):
    lead_fingerprint: str
    source: LeadRankingNodeReferenceResponse
    target: LeadRankingNodeReferenceResponse
    fused_score: float = Field(ge=0.0, le=1.0)
    flow_sage_score: float | None = Field(default=None, ge=0.0, le=1.0)
    lead_ranking_score: float | None = Field(default=None, ge=0.0, le=1.0)
    agreement_status: str = Field(pattern="^(AGREEMENT|SCORE_DISAGREEMENT|FLOW_SAGE_ONLY|LEAD_RANKER_ONLY)$")
    flow_sage_explanation: str | None = None
    lead_ranking_explanation: LeadRankingExplanationResponse | None = None
    flow_sage_provenance: UnifiedLeadProvenanceResponse
    lead_ranking_provenance: UnifiedLeadProvenanceResponse
    evidence_provenance: UnifiedLeadProvenanceResponse
    label: str = "UNVERIFIED INVESTIGATIVE LEAD"


class UnifiedIntelligenceSuggestionsResponse(BaseModel):
    available: bool
    case_id: uuid.UUID
    top_k: int = Field(ge=1, le=50)
    fusion_weights: FusionWeightsResponse
    graph_snapshots_match: bool | None = None
    flow_sage: FusionModelStatusResponse
    lead_ranking: FusionModelStatusResponse
    suggestions: list[UnifiedLeadResponse] = Field(default_factory=list)


class BehaviourShiftIndicatorResponse(BaseModel):
    kind: str
    explanation: str
    baseline_count: int | None = None
    recent_count: int | None = None
    ratio: float | None = None
    baseline_peak_utc_hour: int | None = None
    recent_peak_utc_hour: int | None = None
    activities: list[str] = Field(default_factory=list)
    new_transitions: list[str] = Field(default_factory=list)


class BehaviourShiftSuggestionResponse(BaseModel):
    subject_ref: str
    severity: str
    baseline: dict | None
    recent: dict | None
    indicators: list[BehaviourShiftIndicatorResponse]
    timestamps: list[str]
    source_event_ids: list[str]
    source_evidence_ids: list[str]
    limitations: list[str]


class BehaviourShiftResponse(BaseModel):
    case_id: uuid.UUID
    model_version: str
    observations: int
    timed_observations: int
    untimed_observations: int
    suggestions: list[BehaviourShiftSuggestionResponse]


class GapSuggestionResponse(BaseModel):
    gap_type: str
    status: str
    priority: str
    title: str
    why_it_matters: str
    source_evidence_ids: list[str]
    source_event_ids: list[str]
    entity_refs: list[str]
    details: dict


class GapPredictorResponse(BaseModel):
    case_id: uuid.UUID
    model_version: str
    evidence_count: int
    event_count: int
    suggestions: list[GapSuggestionResponse]
    limitations: list[str]
