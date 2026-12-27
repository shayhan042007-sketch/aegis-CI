import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class CreateConversationRequest(BaseModel):
    title: str = Field(default="New Investigation Session", min_length=2, max_length=200)


class AskAssistantRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


class AssistantMessageDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    intent: str | None
    extracted_entities: dict
    tools_executed: list[str]
    structured_findings: list[dict]
    evidence_refs: list[dict]
    claim_refs: list[dict]
    created_at: datetime


class AssistantConversationSummaryDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class AssistantConversationDetailDTO(AssistantConversationSummaryDTO):
    messages: list[AssistantMessageDTO] = []


class AskAssistantResponseDTO(BaseModel):
    conversation_id: uuid.UUID
    user_message: AssistantMessageDTO
    assistant_message: AssistantMessageDTO
    provider_used: str
