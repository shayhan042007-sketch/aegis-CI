import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.models.case import CaseStatus
from app.models.evidence import EvidenceCategory, IntegrityResult, TransferStatus


# --- Case Management Schemas ---

class CaseAssignmentItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    io_user_id: uuid.UUID
    io_full_name: str
    io_email: str
    assigned_by_user_id: uuid.UUID
    assignment_reason: str | None
    is_active: bool
    assigned_at: datetime
    unassigned_at: datetime | None
    unassigned_reason: str | None


class CaseListItem(BaseModel):
    id: uuid.UUID
    case_number: str
    origin_complaint_id: uuid.UUID
    origin_complaint_ref: str
    title: str
    category: str
    district: str
    status: str
    assigned_io_names: list[str]
    created_at: datetime
    updated_at: datetime


class CaseListResponse(BaseModel):
    items: list[CaseListItem]
    total: int
    page: int
    page_size: int


class CaseDashboardResponse(BaseModel):
    total_assigned: int
    newly_assigned: int
    under_investigation: int
    awaiting_evidence: int
    requiring_attention: int
    recent_cases: list[CaseListItem]


class CaseStatusHistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    from_status: str | None
    to_status: str
    reason: str | None
    changed_by_user_id: uuid.UUID
    created_at: datetime


class CaseInvestigationNoteItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    author_user_id: uuid.UUID
    author_name: str
    category: str | None
    note_text: str
    created_at: datetime


class CaseDetailResponse(BaseModel):
    id: uuid.UUID
    case_number: str
    origin_complaint_id: uuid.UUID
    origin_complaint_ref: str
    origin_complaint_summary: str
    title: str
    category: str
    district: str
    status: str
    status_reason: str | None
    created_by_user_id: uuid.UUID
    created_at: datetime
    updated_at: datetime
    assignments: list[CaseAssignmentItem]
    status_history: list[CaseStatusHistoryItem]
    investigation_notes: list[CaseInvestigationNoteItem]
    evidence_count: int


class CaseStatusUpdateRequest(BaseModel):
    status: CaseStatus
    reason: str | None = Field(default=None, max_length=1000)


class CaseNoteCreateRequest(BaseModel):
    category: str | None = Field(default=None, max_length=80)
    note_text: str = Field(min_length=2, max_length=5000)


class CaseAssignmentCreateRequest(BaseModel):
    io_user_id: uuid.UUID
    reason: str = Field(min_length=3, max_length=500)


class CaseAssignmentRemoveRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


# --- Evidence Intake, Integrity & Custody Schemas (NO vault paths exposed!) ---

class EvidenceListItem(BaseModel):
    id: uuid.UUID
    evidence_number: str
    case_id: uuid.UUID
    title: str
    category: EvidenceCategory
    evidence_type: str
    source_organization: str
    source_reference_number: str | None
    original_filename: str
    detected_mime_type: str
    file_size_bytes: int
    original_sha256: str
    review_status: str = "PENDING_REVIEW"
    reviewed_by_user_id: uuid.UUID | None = None
    review_note: str | None = None
    reviewed_at: datetime | None = None
    date_received: datetime
    created_at: datetime


class EvidenceIntegrityCheckItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    checked_by_user_id: uuid.UUID
    expected_sha256: str
    computed_sha256: str | None
    result: IntegrityResult
    remarks: str | None
    checked_at: datetime

    @computed_field
    @property
    def status(self) -> str:
        return {IntegrityResult.VERIFIED: "VERIFIED", IntegrityResult.INTEGRITY_MISMATCH: "INTEGRITY_MISMATCH", IntegrityResult.MISSING_FILE: "VERIFICATION_UNAVAILABLE"}[self.result]

    @computed_field
    @property
    def current_sha256(self) -> str | None:
        return self.computed_sha256

    @computed_field
    @property
    def explanation(self) -> str:
        if self.result == IntegrityResult.VERIFIED:
            return "The current file bytes match the stored original SHA-256. This does not establish source authenticity or chain of custody."
        if self.result == IntegrityResult.INTEGRITY_MISMATCH:
            return "The current file bytes differ from the stored original SHA-256. The original hash remains unchanged."
        return "Verification unavailable: the original file could not be read from the evidence vault."


class EvidenceChainEventItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_id: uuid.UUID
    case_id: uuid.UUID
    event_type: str
    actor_user_id: uuid.UUID
    source_officer_id: uuid.UUID | None
    destination_officer_id: uuid.UUID | None
    action_description: str
    reason: str | None
    sha256_snapshot: str | None
    created_at: datetime


class EvidenceWorkingCopyItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_id: uuid.UUID
    created_by_user_id: uuid.UUID
    purpose: str
    working_sha256: str
    created_at: datetime


class EvidenceTransferItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_id: uuid.UUID
    from_officer_id: uuid.UUID
    to_officer_id: uuid.UUID
    reason: str
    status: TransferStatus
    initiated_at: datetime
    acknowledged_at: datetime | None
    acknowledgement_remarks: str | None


class EvidenceDetailResponse(EvidenceListItem):
    description: str
    coverage_start: datetime | None
    coverage_end: datetime | None
    receiving_officer_name: str
    remarks: str | None
    uploaded_by_user_id: uuid.UUID
    integrity_checks: list[EvidenceIntegrityCheckItem] = []
    working_copies: list[EvidenceWorkingCopyItem] = []
    transfers: list[EvidenceTransferItem] = []


class CreateWorkingCopyRequest(BaseModel):
    purpose: str = Field(min_length=3, max_length=200)


class InitiateTransferRequest(BaseModel):
    to_officer_id: uuid.UUID
    reason: str = Field(min_length=3, max_length=500)


class AcknowledgeTransferRequest(BaseModel):
    remarks: str | None = Field(default="Evidence custody acknowledged.", max_length=500)
