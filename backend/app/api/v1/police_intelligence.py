import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.permissions import require_io, verify_io_case_access
from app.db.session import get_db
from app.models.intelligence import (
    IntelCorrelation,
    IntelEntity,
    IntelEntityRelationship,
    IntelGuidanceItem,
    IntelIdentityWindow,
    IntelPattern,
    IntelligenceAnalysisRun,
)
from app.models.user import User
from app.schemas.intelligence import (
    AnalysisRunResponse,
    IntelCorrelationResponse,
    IntelEntityResponse,
    IntelGuidanceResponse,
    IntelIdentityWindowResponse,
    IntelPatternResponse,
    IntelRelationshipResponse,
    ReviewRelationshipRequest,
    RunIntelligenceRequest,
    UpdateGuidanceStatusRequest,
)
from app.services.intelligence.correlation import run_cross_record_correlation
from app.services.intelligence.entity_resolution import run_entity_resolution
from app.services.intelligence.graph import build_evidence_graph
from app.services.intelligence.guidance import run_investigation_guidance
from app.services.intelligence.pattern_detection import run_pattern_detection

router = APIRouter(prefix="/police", tags=["police-intelligence"])


def _log_run(
    db: Session,
    *,
    case_id: uuid.UUID,
    module_name: str,
    user: User,
    config: dict,
    summary: dict,
) -> IntelligenceAnalysisRun:
    run = IntelligenceAnalysisRun(
        case_id=case_id,
        module_name=module_name,
        initiated_by_user_id=user.id,
        status="COMPLETED",
        config_snapshot=config,
        summary=summary,
    )
    db.add(run)
    db.flush()
    record_audit_event(
        db,
        actor_user_id=user.id,
        action=f"INTELLIGENCE_{module_name}_RUN",
        object_type="case",
        object_id=str(case_id),
    )
    db.commit()
    db.refresh(run)
    return run


@router.post("/cases/{case_id}/intelligence/run-all", response_model=AnalysisRunResponse)
def run_full_intelligence_pipeline(
    case_id: uuid.UUID,
    payload: RunIntelligenceRequest = RunIntelligenceRequest(),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    s1 = run_entity_resolution(db, case_id, name_threshold=payload.name_threshold)
    s2 = run_cross_record_correlation(db, case_id, time_window_minutes=payload.time_window_minutes)
    s3 = run_pattern_detection(
        db, case_id, repeat_contact_threshold=payload.repeat_contact_threshold
    )
    s4 = run_investigation_guidance(db, case_id)
    summary = {"entity_resolution": s1, "correlation": s2, "pattern_detection": s3, "guidance": s4}
    return _log_run(
        db,
        case_id=case_id,
        module_name="FULL_PIPELINE",
        user=current_user,
        config=payload.model_dump(),
        summary=summary,
    )


@router.post("/cases/{case_id}/intelligence/entity-resolution", response_model=AnalysisRunResponse)
def trigger_entity_resolution(
    case_id: uuid.UUID,
    payload: RunIntelligenceRequest = RunIntelligenceRequest(),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    summary = run_entity_resolution(db, case_id, name_threshold=payload.name_threshold)
    return _log_run(
        db,
        case_id=case_id,
        module_name="ENTITY_RESOLUTION",
        user=current_user,
        config={"name_threshold": payload.name_threshold},
        summary=summary,
    )


@router.post("/cases/{case_id}/intelligence/correlation", response_model=AnalysisRunResponse)
def trigger_correlation(
    case_id: uuid.UUID,
    payload: RunIntelligenceRequest = RunIntelligenceRequest(),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    summary = run_cross_record_correlation(
        db, case_id, time_window_minutes=payload.time_window_minutes
    )
    return _log_run(
        db,
        case_id=case_id,
        module_name="CORRELATION",
        user=current_user,
        config={"time_window_minutes": payload.time_window_minutes},
        summary=summary,
    )


@router.post("/cases/{case_id}/intelligence/pattern-detection", response_model=AnalysisRunResponse)
def trigger_pattern_detection(
    case_id: uuid.UUID,
    payload: RunIntelligenceRequest = RunIntelligenceRequest(),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    summary = run_pattern_detection(
        db, case_id, repeat_contact_threshold=payload.repeat_contact_threshold
    )
    return _log_run(
        db,
        case_id=case_id,
        module_name="PATTERN_DETECTION",
        user=current_user,
        config={"repeat_contact_threshold": payload.repeat_contact_threshold},
        summary=summary,
    )


@router.post("/cases/{case_id}/intelligence/guidance", response_model=AnalysisRunResponse)
def trigger_guidance(
    case_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    summary = run_investigation_guidance(db, case_id)
    return _log_run(
        db,
        case_id=case_id,
        module_name="GUIDANCE",
        user=current_user,
        config={},
        summary=summary,
    )


@router.get("/cases/{case_id}/intelligence/runs", response_model=list[AnalysisRunResponse])
def list_analysis_runs(
    case_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    rows = (
        db.execute(
            select(IntelligenceAnalysisRun)
            .where(IntelligenceAnalysisRun.case_id == case_id)
            .order_by(desc(IntelligenceAnalysisRun.created_at))
        )
        .scalars()
        .all()
    )
    return [AnalysisRunResponse.model_validate(r) for r in rows]


@router.get("/cases/{case_id}/intelligence/entities", response_model=list[IntelEntityResponse])
def list_entities(
    case_id: uuid.UUID,
    entity_type: str | None = Query(default=None),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    stmt = select(IntelEntity).where(IntelEntity.case_id == case_id)
    if entity_type:
        stmt = stmt.where(IntelEntity.entity_type == entity_type)
    rows = db.execute(stmt.order_by(IntelEntity.entity_type, IntelEntity.display_name)).scalars().all()
    return [IntelEntityResponse.model_validate(r) for r in rows]


@router.get(
    "/cases/{case_id}/intelligence/relationships",
    response_model=list[IntelRelationshipResponse],
)
def list_relationships(
    case_id: uuid.UUID,
    relationship_type: str | None = Query(default=None),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    stmt = select(IntelEntityRelationship).where(IntelEntityRelationship.case_id == case_id)
    if relationship_type:
        stmt = stmt.where(IntelEntityRelationship.relationship_type == relationship_type)
    rows = db.execute(stmt).scalars().all()
    return [IntelRelationshipResponse.model_validate(r) for r in rows]


@router.patch(
    "/intelligence/relationships/{rel_id}",
    response_model=IntelRelationshipResponse,
)
def review_candidate_relationship(
    rel_id: uuid.UUID,
    payload: ReviewRelationshipRequest,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    rel = db.execute(
        select(IntelEntityRelationship).where(IntelEntityRelationship.id == rel_id)
    ).scalar_one_or_none()
    if rel is None:
        raise HTTPException(status_code=404, detail="Relationship not found.")
    verify_io_case_access(db, rel.case_id, current_user)
    rel.review_status = payload.review_status
    rel.reviewed_by_user_id = current_user.id
    if payload.review_status == "CONFIRMED_BY_IO":
        rel.confidence_category = "CONFIRMED"
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action=f"RELATIONSHIP_{payload.review_status}",
        object_type="intel_entity_relationship",
        object_id=str(rel.id),
    )
    db.commit()
    db.refresh(rel)
    return IntelRelationshipResponse.model_validate(rel)


@router.get(
    "/cases/{case_id}/intelligence/identity-history",
    response_model=list[IntelIdentityWindowResponse],
)
def list_identity_history(
    case_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    rows = (
        db.execute(
            select(IntelIdentityWindow)
            .where(IntelIdentityWindow.case_id == case_id)
            .order_by(IntelIdentityWindow.identifier_value, IntelIdentityWindow.valid_from)
        )
        .scalars()
        .all()
    )
    return [IntelIdentityWindowResponse.model_validate(r) for r in rows]


@router.get(
    "/cases/{case_id}/intelligence/correlations",
    response_model=list[IntelCorrelationResponse],
)
def list_correlations(
    case_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    rows = (
        db.execute(select(IntelCorrelation).where(IntelCorrelation.case_id == case_id))
        .scalars()
        .all()
    )
    return [IntelCorrelationResponse.model_validate(r) for r in rows]


@router.get("/cases/{case_id}/intelligence/patterns", response_model=list[IntelPatternResponse])
def list_patterns(
    case_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    rows = (
        db.execute(select(IntelPattern).where(IntelPattern.case_id == case_id)).scalars().all()
    )
    return [IntelPatternResponse.model_validate(r) for r in rows]


@router.get("/cases/{case_id}/intelligence/guidance", response_model=list[IntelGuidanceResponse])
def list_guidance(
    case_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    rows = (
        db.execute(
            select(IntelGuidanceItem)
            .where(IntelGuidanceItem.case_id == case_id)
            .order_by(IntelGuidanceItem.priority, IntelGuidanceItem.created_at)
        )
        .scalars()
        .all()
    )
    return [IntelGuidanceResponse.model_validate(r) for r in rows]


@router.patch("/intelligence/guidance/{guidance_id}", response_model=IntelGuidanceResponse)
def update_guidance_status(
    guidance_id: uuid.UUID,
    payload: UpdateGuidanceStatusRequest,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    item = db.execute(
        select(IntelGuidanceItem).where(IntelGuidanceItem.id == guidance_id)
    ).scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Guidance item not found.")
    verify_io_case_access(db, item.case_id, current_user)
    item.status = payload.status
    item.updated_by_user_id = current_user.id
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        action=f"GUIDANCE_STATUS_{payload.status}",
        object_type="intel_guidance_item",
        object_id=str(item.id),
    )
    db.commit()
    db.refresh(item)
    return IntelGuidanceResponse.model_validate(item)


@router.get("/cases/{case_id}/intelligence/graph")
def get_case_evidence_graph(
    case_id: uuid.UUID,
    entity_type: str | None = Query(default=None),
    relationship_type: str | None = Query(default=None),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    return build_evidence_graph(
        db, case_id, entity_type=entity_type, relationship_type=relationship_type
    )
