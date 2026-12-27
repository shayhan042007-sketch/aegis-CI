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


class ReviewRelationshipRequest(BaseModel):
    review_status: str = Field(pattern="^(CONFIRMED_BY_IO|REJECTED_BY_IO)$")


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
