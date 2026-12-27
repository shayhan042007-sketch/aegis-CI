import uuid
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field

from app.models.complaint import ComplaintStatus


class ComplaintCreateRequest(BaseModel):
    complainant_name: str | None = Field(default=None, max_length=150)
    complainant_phone: str | None = Field(default=None, max_length=32)
    address: str = Field(min_length=5, max_length=1000)
    district: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)

    category: str = Field(min_length=2, max_length=80)
    incident_datetime: datetime
    incident_description: str = Field(min_length=15, max_length=5000)
    amount_lost: Decimal | None = Field(default=None, ge=0)
    transaction_id: str | None = Field(default=None, max_length=120)
    bank_name: str | None = Field(default=None, max_length=150)
    account_or_upi: str | None = Field(default=None, max_length=150)
    suspected_identifiers: str | None = Field(default=None, max_length=2000)
    idempotency_key: str | None = Field(default=None, max_length=64)


class AttachmentPublicResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    original_filename: str
    detected_mime_type: str
    file_size_bytes: int
    sha256_hash: str
    created_at: datetime


class StatusHistoryPublicResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    from_status: str | None
    to_status: str
    public_note: str | None
    created_at: datetime


class InfoRequestPublicResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question_text: str
    is_resolved: bool
    created_at: datetime


class ComplaintResponsePublicDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    info_request_id: uuid.UUID | None
    response_text: str
    created_at: datetime


class ComplainantComplaintSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reference_number: str
    category: str
    district: str
    status: ComplaintStatus
    amount_lost: Decimal | None
    public_status_message: str | None
    created_at: datetime
    updated_at: datetime


class ComplainantComplaintDetail(ComplainantComplaintSummary):
    complainant_name: str
    complainant_phone: str
    complainant_email: str
    address: str
    state: str
    incident_datetime: datetime
    incident_description: str
    transaction_id: str | None
    bank_name: str | None
    account_or_upi: str | None
    suspected_identifiers: str | None
    attachments: list[AttachmentPublicResponse] = []
    status_history: list[StatusHistoryPublicResponse] = []
    information_requests: list[InfoRequestPublicResponse] = []
    responses: list[ComplaintResponsePublicDTO] = []


class ComplainantDashboardResponse(BaseModel):
    total_submitted: int
    awaiting_review: int
    info_required: int
    under_review: int
    recent_complaints: list[ComplainantComplaintSummary]


class ComplainantResponseCreateRequest(BaseModel):
    info_request_id: uuid.UUID | None = None
    response_text: str = Field(min_length=3, max_length=4000)


# --- Police / IO DTOs ---

class InternalNoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    author_user_id: uuid.UUID
    note_text: str
    created_at: datetime


class LinkedCaseSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_number: str
    status: str
    created_by_user_id: uuid.UUID
    created_at: datetime


class PoliceQueueItem(BaseModel):
    id: uuid.UUID
    reference_number: str
    complainant_name: str
    category: str
    district: str
    amount_lost: Decimal | None
    status: ComplaintStatus
    assigned_reviewer_id: uuid.UUID | None
    is_accepted_decision: bool
    created_at: datetime
    updated_at: datetime


class PoliceQueueResponse(BaseModel):
    items: list[PoliceQueueItem]
    total: int
    page: int
    page_size: int


class PoliceComplaintDetail(ComplainantComplaintDetail):
    assigned_reviewer_id: uuid.UUID | None
    is_accepted_decision: bool
    decision_reason: str | None
    internal_notes: list[InternalNoteResponse] = []
    linked_case: LinkedCaseSummary | None = None


class RequestInformationPayload(BaseModel):
    question_text: str = Field(min_length=5, max_length=2000)


class InternalNotePayload(BaseModel):
    note_text: str = Field(min_length=2, max_length=4000)


class MarkInfoReceivedPayload(BaseModel):
    public_note: str | None = Field(default="Additional information reviewed by officer.", max_length=500)


class AcceptComplaintPayload(BaseModel):
    note: str | None = Field(default="Complaint accepted for investigation.", max_length=500)


class RejectComplaintPayload(BaseModel):
    reason: str = Field(min_length=5, max_length=1000)
    public_explanation: str = Field(min_length=5, max_length=1000)
