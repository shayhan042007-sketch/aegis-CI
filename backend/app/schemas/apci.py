import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class ClaimEvidenceLinkDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_id: uuid.UUID
    evidence_sha256: str
    processing_run_id: uuid.UUID | None
    normalized_event_id: uuid.UUID | None
    source_row_number: int | None
    source_page_number: int | None
    relevant_fields: dict
    provenance_note: str


class AssumptionHistoryDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    from_status: str
    to_status: str
    rationale: str
    changed_by_user_id: uuid.UUID
    changed_at: datetime


class ClaimAssumptionDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    claim_id: uuid.UUID
    description: str
    category: str
    reason_required: str
    supporting_basis: str | None
    status: str
    is_critical: bool
    impact_if_false: str
    evidence_needed_to_resolve: str
    history: list[AssumptionHistoryDTO] = []


class UpdateAssumptionRequest(BaseModel):
    status: str = Field(pattern="^(UNRESOLVED|SUPPORTED|REJECTED|NOT_APPLICABLE)$")
    rationale: str = Field(min_length=5, max_length=1000)


class InterpretationScenarioDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    scenario_key: str
    scenario_description: str
    assumption_tested: str
    claim_survives: bool
    outcome_summary: str
    evidence_refs: list[str]


class InterpretationSweepDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    claim_version: int
    tested_assumptions: list
    resulting_robustness: str
    computation_version: str
    scope_note: str
    created_at: datetime
    scenarios: list[InterpretationScenarioDTO] = []


class CounterEvidenceDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    counter_type: str
    title: str
    description: str
    severity: str
    source_refs: list[str]


class ClaimVersionDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version_number: int
    claim_statement: str
    robustness: str
    robustness_explanation: str
    semantic_ceiling_violated: bool
    change_reason: str
    output_hash: str
    computation_version: str
    created_at: datetime


class ClaimVerificationRunDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    claim_version: int
    computation_version: str
    rule_config_version: str
    output_hash: str
    verification_passed: bool
    checks_detail: dict
    executed_at: datetime


class ClaimIntelligenceReferenceHistoryDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    claim_id: uuid.UUID
    generation_batch_id: uuid.UUID
    reference_role: str
    reference_key: str
    reference_type: str
    reference_payload: dict
    observed_at: datetime


class ClaimStalenessHistoryDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    claim_id: uuid.UUID
    event_type: str
    previous_digest: str | None
    observed_digest: str
    reason: str
    actor_user_id: uuid.UUID | None
    rationale: str | None
    created_at: datetime


class AcknowledgeClaimReassessmentRequest(BaseModel):
    rationale: str = Field(min_length=5, max_length=1000)


class ClaimSummaryDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    title: str
    claim_statement: str
    claim_category: str
    claim_type: str
    robustness: str
    robustness_explanation: str
    semantic_ceiling_violated: bool
    current_version: int
    is_stale: bool
    stale_at: datetime | None
    stale_reason: str | None
    created_at: datetime
    updated_at: datetime


class ClaimDetailDTO(ClaimSummaryDTO):
    proposed_statement: str
    semantic_ceiling_statement: str
    coverage_limitations: str | None
    alternative_interpretations: list[str]
    evidence_links: list[ClaimEvidenceLinkDTO] = []
    assumptions: list[ClaimAssumptionDTO] = []
    counter_evidence: list[CounterEvidenceDTO] = []
    sweeps: list[InterpretationSweepDTO] = []
    versions: list[ClaimVersionDTO] = []
    verifications: list[ClaimVerificationRunDTO] = []


class AuvEvaluationDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    request_title: str
    suggested_evidence_request: str
    assumption_category: str
    auv_score: float
    priority: str
    affected_claim_ids: list[str]
    affected_assumption_ids: list[str]
    resolves_blocking_issue: bool
    effort_weight: float
    explanation: str
    formula_used: str


class CreateManualClaimRequest(BaseModel):
    title: str = Field(min_length=5, max_length=220)
    proposed_statement: str = Field(min_length=10, max_length=3000)
    claim_category: str = Field(min_length=2, max_length=60)
    claim_type: str = Field(pattern="^(OBSERVATION|INFERENCE|HYPOTHESIS)$")
    event_ids: list[uuid.UUID] = []
