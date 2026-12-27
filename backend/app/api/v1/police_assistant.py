import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.permissions import require_io, verify_io_case_access
from app.db.session import get_db
from app.models.assistant import AssistantConversation, AssistantMessage
from app.models.user import User
from app.schemas.assistant import (
    AskAssistantRequest,
    AskAssistantResponseDTO,
    AssistantConversationDetailDTO,
    AssistantConversationSummaryDTO,
    AssistantMessageDTO,
    CreateConversationRequest,
)
from app.services.ai.query_understanding import classify_query
from app.services.ai.response_generator import generate_grounded_response
from app.services.ai.tool_router import route_investigation_tools

router = APIRouter(prefix="/police", tags=["police-assistant"])


def _get_authorized_conversation(
    db: Session,
    case_id: uuid.UUID,
    conversation_id: uuid.UUID,
    user: User,
) -> AssistantConversation:
    verify_io_case_access(db, case_id, user)
    conv = db.execute(
        select(AssistantConversation).where(AssistantConversation.id == conversation_id)
    ).scalar_one_or_none()
    if conv is None or conv.case_id != case_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found in this case.",
        )
    return conv


@router.get(
    "/cases/{case_id}/assistant/conversations",
    response_model=list[AssistantConversationSummaryDTO],
)
def list_conversations(
    case_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    rows = (
        db.execute(
            select(AssistantConversation)
            .where(AssistantConversation.case_id == case_id)
            .order_by(desc(AssistantConversation.updated_at))
        )
        .scalars()
        .all()
    )
    return [AssistantConversationSummaryDTO.model_validate(c) for c in rows]


@router.post(
    "/cases/{case_id}/assistant/conversations",
    response_model=AssistantConversationDetailDTO,
    status_code=status.HTTP_201_CREATED,
)
def create_conversation(
    case_id: uuid.UUID,
    payload: CreateConversationRequest,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    conv = AssistantConversation(
        case_id=case_id,
        io_user_id=current_user.id,
        title=payload.title.strip(),
    )
    db.add(conv)
    db.flush()
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="ASSISTANT_CONVERSATION_CREATED",
        object_type="assistant_conversation",
        object_id=str(conv.id),
    )
    db.commit()
    db.refresh(conv)
    return AssistantConversationDetailDTO.model_validate(conv)


@router.get(
    "/cases/{case_id}/assistant/conversations/{conversation_id}",
    response_model=AssistantConversationDetailDTO,
)
def get_conversation_detail(
    case_id: uuid.UUID,
    conversation_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    conv = _get_authorized_conversation(db, case_id, conversation_id, current_user)
    return AssistantConversationDetailDTO.model_validate(conv)


@router.post(
    "/cases/{case_id}/assistant/conversations/{conversation_id}/ask",
    response_model=AskAssistantResponseDTO,
)
def ask_investigation_assistant(
    case_id: uuid.UUID,
    conversation_id: uuid.UUID,
    payload: AskAssistantRequest,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    conv = _get_authorized_conversation(db, case_id, conversation_id, current_user)
    parsed = classify_query(payload.question)

    # Auto-title new conversations from first user question
    if len(conv.messages) == 0 and conv.title == "New Investigation Session":
        conv.title = payload.question.strip()[:80]

    user_msg = AssistantMessage(
        conversation_id=conv.id,
        case_id=case_id,
        role="USER",
        content=payload.question.strip(),
        intent=parsed.intent,
        extracted_entities=parsed.extracted_entities,
        tools_executed=[],
        structured_findings=[],
        evidence_refs=[],
        claim_refs=[],
    )
    db.add(user_msg)

    all_intents = [parsed.intent, *parsed.secondary_intents]
    bundle = route_investigation_tools(db, case_id, all_intents)
    pkg = generate_grounded_response(parsed, bundle)

    assistant_msg = AssistantMessage(
        conversation_id=conv.id,
        case_id=case_id,
        role="ASSISTANT",
        content=pkg.answer_text,
        intent=parsed.intent,
        extracted_entities=parsed.extracted_entities,
        tools_executed=bundle.tools_executed,
        structured_findings=pkg.findings,
        evidence_refs=pkg.evidence_refs,
        claim_refs=pkg.claim_refs,
    )
    db.add(assistant_msg)
    db.flush()

    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="ASSISTANT_QUERY_EXECUTED",
        object_type="assistant_message",
        object_id=str(assistant_msg.id),
    )
    db.commit()
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    return AskAssistantResponseDTO(
        conversation_id=conv.id,
        user_message=AssistantMessageDTO.model_validate(user_msg),
        assistant_message=AssistantMessageDTO.model_validate(assistant_msg),
        provider_used=pkg.provider_used,
    )
