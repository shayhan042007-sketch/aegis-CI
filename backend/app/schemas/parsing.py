import uuid
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field

from app.models.parsing import ParserType, ProcessingStatus


class MappingPreviewRequest(BaseModel):
    parser_type: ParserType | None = None
    manual_mapping: dict[str, str] | None = None


class MappingPreviewResponse(BaseModel):
    evidence_id: uuid.UUID
    format_name: str
    requires_ocr_review: bool
    parser_type: str
    source_headers: list[str]
    proposed_mapping: dict[str, str]
    ambiguous_fields: dict[str, list[str]]
    missing_required_fields: list[str]
    is_ready: bool
    sample_rows: list[dict] = []


class StartProcessingRequest(BaseModel):
    parser_type: ParserType
    column_mapping: dict[str, str] | None = None
    default_timezone: str | None = Field(default=None, max_length=64)
    default_currency: str | None = Field(default=None, max_length=12)
    requested_start: datetime | None = None
    requested_end: datetime | None = None
    run_synchronously: bool = False


class ProcessingRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    evidence_id: uuid.UUID
    parser_type: str
    parser_name: str
    parser_version: str
    input_sha256: str
    status: ProcessingStatus
    total_rows: int
    valid_rows: int
    warning_rows: int
    quarantined_rows: int
    duplicate_rows: int
    error_message: str | None
    output_summary: dict | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class NormalizedEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_id: uuid.UUID
    processing_run_id: uuid.UUID
    record_type: str
    source_row_number: int
    source_page_number: int | None
    source_record_id: str | None
    validation_status: str
    warning_messages: list[str]
    original_timestamp_raw: str | None
    original_timezone_raw: str | None
    normalized_timestamp_utc: datetime | None
    timestamp_uncertain: bool
    timezone_assumption: str | None
    primary_identifier_raw: str | None
    primary_identifier_norm: str | None
    secondary_identifier_raw: str | None
    secondary_identifier_norm: str | None
    amount_raw: str | None
    amount_decimal: Decimal | None
    currency: str | None
    ip_address_raw: str | None
    ip_address_norm: str | None
    source_port: int | None
    dest_ip_norm: str | None
    dest_port: int | None
    latitude: Decimal | None
    longitude: Decimal | None
    normalized_payload: dict
    original_row_data: dict


class RejectedRowResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    processing_run_id: uuid.UUID
    source_row_number: int
    original_row_data: dict
    validation_errors: list[str]
    warning_messages: list[str]
    review_status: str
    review_note: str | None


class ReviewActionRequest(BaseModel):
    review_status: str = Field(pattern="^(ACKNOWLEDGED|DISMISSED|CONFIRMED_DUPLICATE|DISTINCT_EVENTS)$")
    review_note: str | None = Field(default=None, max_length=500)


class DuplicateCandidateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    processing_run_id: uuid.UUID
    event_id: uuid.UUID
    matched_event_id: uuid.UUID
    evidence_id: uuid.UUID
    matched_evidence_id: uuid.UUID
    duplicate_kind: str
    matching_basis: str
    fingerprint: str
    review_status: str


class CoverageManifestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_id: uuid.UUID
    processing_run_id: uuid.UUID
    parser_version: str
    requested_start: datetime | None
    requested_end: datetime | None
    observed_start: datetime | None
    observed_end: datetime | None
    coverage_classification: str
    total_rows: int
    valid_rows: int
    warning_rows: int
    quarantined_rows: int
    duplicate_rows: int
    missing_required_fields: list[str]
    detected_gaps: list[dict]
    notes: str | None
    created_at: datetime
