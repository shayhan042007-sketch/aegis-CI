import hashlib
import json
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import desc, select, text
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.config import settings
from app.core.permissions import require_io, verify_io_case_access
from app.db.session import get_db
from app.models.intelligence import (
    IntelCorrelation,
    IntelEntity,
    IntelEntityRelationship,
    IntelGuidanceItem,
    IntelIdentityWindow,
    IntelPattern,
    IntelEntityIdentifier,
    IntelGuidanceStatusHistory,
    IntelRelationshipReviewHistory,
    IntelLeadReviewHistory,
    IntelligenceAnalysisRun,
)
from app.models.user import User
from app.models.evidence import EvidenceRecord
from app.models.parsing import CoverageManifest, NormalizedEvent
from app.models.apci import ClaimEvidenceLink, ClaimVerificationRun, InvestigationClaim
from app.schemas.intelligence import (
    AnalysisRunResponse,
    IntelCorrelationResponse,
    IntelEntityResponse,
    IntelGuidanceResponse,
    IntelIdentityWindowResponse,
    IntelPatternResponse,
    IntelRelationshipResponse,
    IntelRelationshipReviewHistoryResponse,
    IntelGuidanceStatusHistoryResponse,
    AnalysisRunResultsResponse,
    FlowSageLeadResponse,
    FlowSageEvidenceProvenanceResponse,
    FlowSageNodeReferenceResponse,
    FlowSageSuggestionsResponse,
    LeadRankingContributionResponse,
    LeadDispositionHistoryResponse,
    LeadDispositionRequest,
    FusionModelStatusResponse,
    FusionWeightsResponse,
    LeadRankingEvidenceProvenanceResponse,
    LeadRankingExplanationResponse,
    LeadRankingNodeReferenceResponse,
    LeadRankingSuggestionResponse,
    LeadRankingSuggestionsResponse,
    UnifiedIntelligenceSuggestionsResponse,
    BehaviourShiftResponse,
    GapPredictorResponse,
    UnifiedLeadProvenanceResponse,
    UnifiedLeadResponse,
    TamilNameTwinsResponse,
    ScamTypologyResultsResponse,
    ScamTypologyReviewRequest,
    ScamTypologyReviewResponse,
    MoFingerprintSuggestionsResponse,
    ReviewRelationshipRequest,
    RunIntelligenceRequest,
    UpdateGuidanceStatusRequest,
)
from app.services.intelligence.correlation import run_cross_record_correlation
from app.services.intelligence.entity_resolution import run_entity_resolution
from app.services.intelligence.graph import build_evidence_graph
from app.services.intelligence.guidance import run_investigation_guidance
from app.services.intelligence.pattern_detection import run_pattern_detection
from app.services.intelligence.review_history import (
    append_relationship_review,
    find_relationship_by_fingerprint,
    relationship_fingerprint,
)
from app.services.intelligence.case_lock import case_lifecycle_lock
from app.services.intelligence.guidance_history import (
    archive_current_guidance_decisions,
    append_guidance_decision,
    find_guidance_item_by_fingerprint,
    guidance_fingerprint,
)
from app.services.intelligence.snapshot import snapshot_case_results
from app.services.intelligence.flow_graph import build_flow_graph
from app.services.intelligence.lead_ranking_inference import (
    API_MAX_TOP_K,
    LEAD_LABEL,
    LeadRankingInferenceEngine,
    LeadRankingInferenceError,
)
from app.services.intelligence.lead_ranking_model import ModelCompatibilityError
from app.services.intelligence.intelligence_fusion import FusionWeights, fuse_model_suggestions
from app.services.intelligence.tamil_name_matching import (
    DEFAULT_MINIMUM_SCORE,
    DEFAULT_TOP_K,
    MAX_TOP_K,
    find_tamil_name_twins,
)
from app.services.intelligence.scam_typology import (
    MAX_TOP_K as SCAM_TYPOLOGY_MAX_TOP_K,
    MODEL_VERSION as SCAM_TYPOLOGY_MODEL_VERSION,
    TAXONOMY_BY_KEY,
    TAXONOMY_VERSION as SCAM_TYPOLOGY_TAXONOMY_VERSION,
    build_case_typology_context,
    classify_scam_typologies,
)
from app.services.intelligence.scam_typology_reviews import (
    ScamTypologyReviewConflict,
    ScamTypologyReviewSubmission,
    append_scam_typology_review,
    list_scam_typology_reviews,
)
from app.services.intelligence.mo_fingerprint import (
    MAX_TOP_K as MO_MAX_TOP_K,
    find_similar_authorized_cases,
)
from app.models.intelligence import IntelScamTypologyReview
from app.services.notifications import notify_case_users
from app.services.intelligence.lead_review_history import (
    LeadReviewConflict,
    LeadReviewSubmissionIdentity,
    append_lead_disposition,
    check_idempotent_replay,
    lead_fingerprint,
    list_lead_disposition_history,
)
from app.services.intelligence.flow_inference import (
    ArtifactCompatibilityError,
    FlowInferenceEngine,
    InferenceInputError,
)
from app.services.intelligence.model_monitoring import record_fusion, record_inference, timed_start, elapsed_ms
from app.services.intelligence.behaviour_shift import BehaviourEvent, analyze_behaviour
from app.services.intelligence.gap_predictor import predict_gaps

router = APIRouter(prefix="/police", tags=["police-intelligence"])


@router.get("/cases/{case_id}/intelligence/behaviour-shift", response_model=BehaviourShiftResponse)
def get_case_behaviour_shift(
    case_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    """Case-authorized, read-only temporal behaviour suggestions."""
    verify_io_case_access(db, case_id, current_user)
    rows = db.execute(select(NormalizedEvent).where(NormalizedEvent.case_id == case_id).order_by(
        NormalizedEvent.normalized_timestamp_utc, NormalizedEvent.id
    )).scalars().all()
    events = []
    for row in rows:
        raw_key = row.primary_identifier_norm or row.primary_identifier_raw or str(row.evidence_id)
        actor_ref = "subject:" + hashlib.sha256(str(raw_key).encode("utf-8")).hexdigest()[:16]
        events.append(BehaviourEvent(
            event_id=str(row.id), evidence_id=str(row.evidence_id), timestamp=row.normalized_timestamp_utc,
            actor_key=actor_ref,
            activity=str((row.normalized_payload or {}).get("activity") or (row.normalized_payload or {}).get("event_type") or row.record_type or "UNKNOWN")[:80],
            sequence_key=str((row.normalized_payload or {}).get("action") or row.record_type or "UNKNOWN")[:80],
            timestamp_uncertain=bool(row.timestamp_uncertain),
        ))
    result = analyze_behaviour(events)
    return BehaviourShiftResponse(case_id=case_id, **result)


@router.get("/cases/{case_id}/intelligence/gap-predictor", response_model=GapPredictorResponse)
def get_case_gap_predictions(
    case_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    """Case-authorized, read-only evidence and investigation gap suggestions."""
    verify_io_case_access(db, case_id, current_user)
    evidence_rows = db.execute(select(EvidenceRecord).where(EvidenceRecord.case_id == case_id)).scalars().all()
    manifests = db.execute(select(CoverageManifest).where(CoverageManifest.case_id == case_id)).scalars().all()
    events = db.execute(select(NormalizedEvent).where(NormalizedEvent.case_id == case_id)).scalars().all()
    relationships = db.execute(select(IntelEntityRelationship).where(IntelEntityRelationship.case_id == case_id)).scalars().all()
    claims = db.execute(select(InvestigationClaim).where(InvestigationClaim.case_id == case_id)).scalars().all()
    claim_ids = [claim.id for claim in claims]
    links = db.execute(select(ClaimEvidenceLink).where(ClaimEvidenceLink.claim_id.in_(claim_ids))).scalars().all() if claim_ids else []
    verification_rows = db.execute(select(ClaimVerificationRun).where(ClaimVerificationRun.claim_id.in_(claim_ids))).scalars().all() if claim_ids else []
    links_by_claim: dict[uuid.UUID, list] = {}
    for link in links:
        links_by_claim.setdefault(link.claim_id, []).append(link)
    current_claim_versions = {claim.id: claim.current_version for claim in claims}
    verified_ids = {row.claim_id for row in verification_rows
                    if row.verification_passed and row.claim_version == current_claim_versions.get(row.claim_id)}
    result = predict_gaps(
        evidence=[{"id": str(row.id), "evidence_number": row.evidence_number,
                   "category": getattr(row.category, "value", row.category)} for row in evidence_rows],
        manifests=[{"evidence_id": str(row.evidence_id), "coverage_classification": row.coverage_classification,
                    "missing_required_fields": row.missing_required_fields or [], "detected_gaps": row.detected_gaps or [],
                    "observed_start": row.observed_start, "observed_end": row.observed_end} for row in manifests],
        events=[{"id": str(row.id), "evidence_id": str(row.evidence_id), "timestamp": row.normalized_timestamp_utc,
                 "record_type": row.record_type, "primary_identifier": row.primary_identifier_norm,
                 "secondary_identifier": row.secondary_identifier_norm} for row in events],
        relationships=[{"id": str(row.id), "source_entity_id": str(row.source_entity_id),
                        "target_entity_id": str(row.target_entity_id), "review_status": row.review_status,
                        "source_event_ids": row.source_event_ids or [], "source_evidence_ids": row.source_evidence_ids or []}
                       for row in relationships],
        claims=[{"id": str(row.id), "verified": row.id in verified_ids, "robustness": row.robustness,
                 "evidence_ids": [str(link.evidence_id) for link in links_by_claim.get(row.id, [])],
                 "event_ids": [str(link.normalized_event_id) for link in links_by_claim.get(row.id, []) if link.normalized_event_id]}
                for row in claims],
    )
    return GapPredictorResponse(case_id=case_id, **result)


def _begin_run(
    db: Session,
    *,
    case_id: uuid.UUID,
    module_name: str,
    user: User,
    config: dict,
    idempotency_key: uuid.UUID | None = None,
) -> IntelligenceAnalysisRun:
    archive_current_guidance_decisions(db, case_id)
    before = snapshot_case_results(db, case_id)
    run = IntelligenceAnalysisRun(
        case_id=case_id,
        module_name=module_name,
        initiated_by_user_id=user.id,
        status="RUNNING",
        config_snapshot=config,
        summary={},
        result_snapshot={"before": before, "after": None},
        idempotency_key=idempotency_key,
    )
    db.add(run)
    db.commit()
    return run


def _prepare_idempotent_run(
    db: Session,
    *,
    case_id: uuid.UUID,
    module_name: str,
    user: User,
    config: dict,
    idempotency_key: uuid.UUID | None,
) -> tuple[IntelligenceAnalysisRun, bool]:
    """Return an existing keyed run or create one; bool says whether to execute."""
    if idempotency_key is not None:
        existing = db.execute(
            select(IntelligenceAnalysisRun).where(
                IntelligenceAnalysisRun.case_id == case_id,
                IntelligenceAnalysisRun.module_name == module_name,
                IntelligenceAnalysisRun.idempotency_key == idempotency_key,
            )
        ).scalar_one_or_none()
        if existing is not None:
            if existing.config_snapshot != config or existing.initiated_by_user_id != user.id:
                raise HTTPException(status_code=409, detail="Idempotency-Key was already used for a different request.")
            return existing, existing.status == "RUNNING"
    return _begin_run(
        db,
        case_id=case_id,
        module_name=module_name,
        user=user,
        config=config,
        idempotency_key=idempotency_key,
    ), True


def _start_analysis_transaction(db: Session) -> None:
    # This must be the first statement in the analysis transaction.
    db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))


def _decision_request_hash(
    *, case_id: uuid.UUID, fingerprint: str, user_id: uuid.UUID, decision: str, rationale: str | None
) -> str:
    canonical = json.dumps(
        [str(case_id), fingerprint, str(user_id), decision, rationale],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _complete_run(
    db: Session,
    *,
    run: IntelligenceAnalysisRun,
    user: User,
    summary: dict,
) -> IntelligenceAnalysisRun:
    run.status = "COMPLETED"
    run.summary = summary
    run.result_snapshot = {
        "before": (run.result_snapshot or {}).get("before", {}),
        "after": snapshot_case_results(db, run.case_id),
    }
    record_audit_event(
        db,
        actor_user_id=user.id,
        action=f"INTELLIGENCE_{run.module_name}_RUN",
        object_type="case",
        object_id=str(run.case_id),
    )
    db.commit()
    return run


def _fail_run(db: Session, run_id: uuid.UUID, user: User, exc: Exception) -> None:
    # The run row and pre-run snapshot were committed before analysis began.
    # Roll back all analysis mutations, then persist a safe failure marker.
    db.rollback()
    run = db.execute(
        select(IntelligenceAnalysisRun).where(IntelligenceAnalysisRun.id == run_id)
    ).scalar_one()
    # A commit can reach PostgreSQL and still lose its acknowledgement on the
    # way back to the client. In that case the completed analysis and snapshot
    # are authoritative; never overwrite them with a failure marker.
    if run.status == "COMPLETED":
        return
    run.status = "FAILED"
    run.summary = {"failure": "Analysis failed; prior results were retained.", "failure_type": type(exc).__name__}
    if run.result_snapshot is not None:
        run.result_snapshot = {"before": run.result_snapshot.get("before", {}), "after": None}
    record_audit_event(
        db,
        actor_user_id=user.id,
        action=f"INTELLIGENCE_{run.module_name}_FAILED",
        object_type="case",
        object_id=str(run.case_id),
    )
    db.commit()


@router.post("/cases/{case_id}/intelligence/run-all", response_model=AnalysisRunResponse)
def run_full_intelligence_pipeline(
    case_id: uuid.UUID,
    payload: RunIntelligenceRequest = RunIntelligenceRequest(),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
    idempotency_key: uuid.UUID | None = Header(default=None, alias="Idempotency-Key"),
):
    verify_io_case_access(db, case_id, current_user)
    with case_lifecycle_lock(db, case_id) as locked_db:
        db = locked_db
        verify_io_case_access(db, case_id, current_user)
        run, should_execute = _prepare_idempotent_run(
            db,
            case_id=case_id,
            module_name="FULL_PIPELINE",
            user=current_user,
            config=payload.model_dump(),
            idempotency_key=idempotency_key,
        )
        if not should_execute:
            return AnalysisRunResponse.model_validate(run)
        try:
            _start_analysis_transaction(db)
            s1 = run_entity_resolution(db, case_id, name_threshold=payload.name_threshold)
            s2 = run_cross_record_correlation(db, case_id, time_window_minutes=payload.time_window_minutes)
            s3 = run_pattern_detection(
                db, case_id, repeat_contact_threshold=payload.repeat_contact_threshold
            )
            s4 = run_investigation_guidance(db, case_id)
            summary = {"entity_resolution": s1, "correlation": s2, "pattern_detection": s3, "guidance": s4}
            return _complete_run(db, run=run, user=current_user, summary=summary)
        except Exception as exc:
            _fail_run(db, run.id, current_user, exc)
            raise


@router.post("/cases/{case_id}/intelligence/entity-resolution", response_model=AnalysisRunResponse)
def trigger_entity_resolution(
    case_id: uuid.UUID,
    payload: RunIntelligenceRequest = RunIntelligenceRequest(),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
    idempotency_key: uuid.UUID | None = Header(default=None, alias="Idempotency-Key"),
):
    verify_io_case_access(db, case_id, current_user)
    with case_lifecycle_lock(db, case_id) as locked_db:
        db = locked_db
        verify_io_case_access(db, case_id, current_user)
        run, should_execute = _prepare_idempotent_run(
            db,
            case_id=case_id,
            module_name="ENTITY_RESOLUTION",
            user=current_user,
            config={"name_threshold": payload.name_threshold},
            idempotency_key=idempotency_key,
        )
        if not should_execute:
            return AnalysisRunResponse.model_validate(run)
        try:
            _start_analysis_transaction(db)
            summary = run_entity_resolution(db, case_id, name_threshold=payload.name_threshold)
            return _complete_run(db, run=run, user=current_user, summary=summary)
        except Exception as exc:
            _fail_run(db, run.id, current_user, exc)
            raise


@router.post("/cases/{case_id}/intelligence/correlation", response_model=AnalysisRunResponse)
def trigger_correlation(
    case_id: uuid.UUID,
    payload: RunIntelligenceRequest = RunIntelligenceRequest(),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
    idempotency_key: uuid.UUID | None = Header(default=None, alias="Idempotency-Key"),
):
    verify_io_case_access(db, case_id, current_user)
    with case_lifecycle_lock(db, case_id) as locked_db:
        db = locked_db
        verify_io_case_access(db, case_id, current_user)
        config = {"time_window_minutes": payload.time_window_minutes}
        run, should_execute = _prepare_idempotent_run(
            db,
            case_id=case_id,
            module_name="CORRELATION",
            user=current_user,
            config=config,
            idempotency_key=idempotency_key,
        )
        if not should_execute:
            return AnalysisRunResponse.model_validate(run)
        try:
            _start_analysis_transaction(db)
            summary = run_cross_record_correlation(
                db, case_id, time_window_minutes=payload.time_window_minutes
            )
            return _complete_run(db, run=run, user=current_user, summary=summary)
        except Exception as exc:
            _fail_run(db, run.id, current_user, exc)
            raise


@router.post("/cases/{case_id}/intelligence/pattern-detection", response_model=AnalysisRunResponse)
def trigger_pattern_detection(
    case_id: uuid.UUID,
    payload: RunIntelligenceRequest = RunIntelligenceRequest(),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
    idempotency_key: uuid.UUID | None = Header(default=None, alias="Idempotency-Key"),
):
    verify_io_case_access(db, case_id, current_user)
    with case_lifecycle_lock(db, case_id) as locked_db:
        db = locked_db
        verify_io_case_access(db, case_id, current_user)
        config = {"repeat_contact_threshold": payload.repeat_contact_threshold}
        run, should_execute = _prepare_idempotent_run(
            db,
            case_id=case_id,
            module_name="PATTERN_DETECTION",
            user=current_user,
            config=config,
            idempotency_key=idempotency_key,
        )
        if not should_execute:
            return AnalysisRunResponse.model_validate(run)
        try:
            _start_analysis_transaction(db)
            summary = run_pattern_detection(
                db, case_id, repeat_contact_threshold=payload.repeat_contact_threshold
            )
            return _complete_run(db, run=run, user=current_user, summary=summary)
        except Exception as exc:
            _fail_run(db, run.id, current_user, exc)
            raise


@router.post("/cases/{case_id}/intelligence/guidance", response_model=AnalysisRunResponse)
def trigger_guidance(
    case_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
    idempotency_key: uuid.UUID | None = Header(default=None, alias="Idempotency-Key"),
):
    verify_io_case_access(db, case_id, current_user)
    with case_lifecycle_lock(db, case_id) as locked_db:
        db = locked_db
        verify_io_case_access(db, case_id, current_user)
        run, should_execute = _prepare_idempotent_run(
            db,
            case_id=case_id,
            module_name="GUIDANCE",
            user=current_user,
            config={},
            idempotency_key=idempotency_key,
        )
        if not should_execute:
            return AnalysisRunResponse.model_validate(run)
        try:
            _start_analysis_transaction(db)
            summary = run_investigation_guidance(db, case_id)
            return _complete_run(db, run=run, user=current_user, summary=summary)
        except Exception as exc:
            _fail_run(db, run.id, current_user, exc)
            raise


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


@router.get(
    "/cases/{case_id}/intelligence/runs/{run_id}/results",
    response_model=AnalysisRunResultsResponse,
)
def get_analysis_run_results(
    case_id: uuid.UUID,
    run_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    run = db.execute(
        select(IntelligenceAnalysisRun).where(
            IntelligenceAnalysisRun.id == run_id,
            IntelligenceAnalysisRun.case_id == case_id,
        )
    ).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=404, detail="Intelligence analysis run not found.")
    return AnalysisRunResultsResponse(
        id=run.id,
        case_id=run.case_id,
        module_name=run.module_name,
        status=run.status,
        result_snapshot=run.result_snapshot or {},
        created_at=run.created_at,
    )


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
    "/cases/{case_id}/intelligence/tamil-name-twins",
    response_model=TamilNameTwinsResponse,
)
def list_tamil_name_twins(
    case_id: uuid.UUID,
    top_k: int = Query(default=DEFAULT_TOP_K, ge=1, le=MAX_TOP_K),
    minimum_score: float = Query(default=DEFAULT_MINIMUM_SCORE, ge=0.0, le=100.0),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    """Read-only Tamil/Latin name twin suggestions for the authorized case."""
    verify_io_case_access(db, case_id, current_user)
    return find_tamil_name_twins(db, case_id, top_k=top_k, minimum_score=minimum_score)


@router.get(
    "/cases/{case_id}/intelligence/scam-typologies",
    response_model=ScamTypologyResultsResponse,
)
def list_scam_typologies(
    case_id: uuid.UUID,
    top_k: int = Query(default=SCAM_TYPOLOGY_MAX_TOP_K, ge=1, le=SCAM_TYPOLOGY_MAX_TOP_K),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    context = build_case_typology_context(db, case_id)
    return classify_scam_typologies(context, top_k=top_k)


@router.get(
    "/cases/{case_id}/intelligence/scam-typology-reviews",
    response_model=list[ScamTypologyReviewResponse],
)
def get_scam_typology_reviews(
    case_id: uuid.UUID,
    limit: int = Query(default=200, ge=1, le=500),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    return [ScamTypologyReviewResponse.model_validate(row) for row in list_scam_typology_reviews(db, case_id=case_id, limit=limit)]


@router.post(
    "/cases/{case_id}/intelligence/scam-typology-reviews",
    response_model=ScamTypologyReviewResponse,
    status_code=201,
)
def create_scam_typology_review(
    case_id: uuid.UUID,
    payload: ScamTypologyReviewRequest,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
    idempotency_key: uuid.UUID | None = Header(default=None, alias="Idempotency-Key"),
):
    verify_io_case_access(db, case_id, current_user)
    if idempotency_key is None:
        raise HTTPException(status_code=400, detail="Idempotency-Key header is required for typology review.")
    results = classify_scam_typologies(build_case_typology_context(db, case_id))
    if payload.model_version != SCAM_TYPOLOGY_MODEL_VERSION or payload.taxonomy_version != SCAM_TYPOLOGY_TAXONOMY_VERSION:
        raise HTTPException(status_code=409, detail="Typology model or taxonomy changed; refresh suggestions before review.")
    if payload.classification_fingerprint != results["classification_fingerprint"]:
        raise HTTPException(status_code=409, detail="Case indicators changed; refresh typology suggestions before review.")
    suggestion = next((row for row in results["suggestions"] if row["typology_key"] == payload.typology_key), None)
    if suggestion is None:
        raise HTTPException(status_code=400, detail="Typology key is not present in the current suggestion set.")
    identity = ScamTypologyReviewSubmission(
        case_id=case_id,
        classification_fingerprint=payload.classification_fingerprint,
        typology_key=payload.typology_key,
        decision=payload.decision,
        rationale=payload.rationale.strip() if payload.rationale else None,
        investigator_user_id=current_user.id,
        model_version=payload.model_version,
        taxonomy_version=payload.taxonomy_version,
        classification_score=suggestion["score"],
        source_event_ids=tuple(suggestion["supporting_event_ids"]),
        source_evidence_ids=tuple(suggestion["supporting_evidence_ids"]),
        request_key=idempotency_key,
    )
    try:
        row, replayed = append_scam_typology_review(db, identity=identity)
    except ScamTypologyReviewConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not replayed:
        record_audit_event(
            db,
            actor_user_id=current_user.id,
            action="SCAM_TYPOLOGY_REVIEW_RECORDED",
            object_type="intel_scam_typology_review",
            object_id=str(row.id),
        )
        notify_case_users(db, case_id=case_id, event_key=f"intel-review:typology:{row.id}", kind="INTELLIGENCE_REVIEW_UPDATE",
            title="Intelligence review updated", body="A scam typology suggestion received an investigator review.",
            resource_path=f"/police/cases/{case_id}/intelligence", actor_user_id=current_user.id)
        db.commit()
        db.refresh(row)
    return ScamTypologyReviewResponse.model_validate(row)


@router.get(
    "/cases/{case_id}/intelligence/mo-fingerprint-suggestions",
    response_model=MoFingerprintSuggestionsResponse,
)
def get_mo_fingerprint_suggestions(
    case_id: uuid.UUID,
    top_k: int = Query(default=10, ge=1, le=MO_MAX_TOP_K),
    minimum_score: float = Query(default=20.0, ge=0.0, le=100.0),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    """Compare operational fingerprints only across cases actively assigned to this IO."""
    verify_io_case_access(db, case_id, current_user)
    try:
        result = find_similar_authorized_cases(
            db,
            source_case_id=case_id,
            investigator_user_id=current_user.id,
            top_k=top_k,
            minimum_score=minimum_score,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return MoFingerprintSuggestionsResponse.model_validate(result)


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
    idempotency_key: uuid.UUID | None = Header(default=None, alias="Idempotency-Key"),
):
    rel = db.execute(
        select(IntelEntityRelationship).where(IntelEntityRelationship.id == rel_id)
    ).scalar_one_or_none()
    if rel is None:
        raise HTTPException(status_code=404, detail="Relationship not found.")
    case_id = rel.case_id
    verify_io_case_access(db, case_id, current_user)
    source_before_lock = db.execute(
        select(IntelEntity).where(IntelEntity.id == rel.source_entity_id)
    ).scalar_one()
    target_before_lock = db.execute(
        select(IntelEntity).where(IntelEntity.id == rel.target_entity_id)
    ).scalar_one()
    stable_fingerprint, _, _ = relationship_fingerprint(
        case_id, rel.relationship_type, source_before_lock, target_before_lock
    )
    with case_lifecycle_lock(db, case_id) as locked_db:
        db = locked_db
        verify_io_case_access(db, case_id, current_user)
        rel = db.execute(
            select(IntelEntityRelationship).where(
                IntelEntityRelationship.id == rel_id,
                IntelEntityRelationship.case_id == case_id,
            )
        ).scalar_one_or_none()
        if rel is None:
            resolved = find_relationship_by_fingerprint(db, case_id, stable_fingerprint)
            if resolved is None:
                raise HTTPException(status_code=404, detail="Relationship no longer exists after intelligence rerun.")
            rel, source, target = resolved
        else:
            source = db.execute(select(IntelEntity).where(IntelEntity.id == rel.source_entity_id)).scalar_one()
            target = db.execute(select(IntelEntity).where(IntelEntity.id == rel.target_entity_id)).scalar_one()
        current_fingerprint, _, _ = relationship_fingerprint(case_id, rel.relationship_type, source, target)
        request_hash = _decision_request_hash(
            case_id=case_id,
            fingerprint=current_fingerprint,
            user_id=current_user.id,
            decision=payload.review_status,
            rationale=payload.rationale,
        )
        if idempotency_key is not None:
            prior = db.execute(
                select(IntelRelationshipReviewHistory).where(
                    IntelRelationshipReviewHistory.case_id == case_id,
                    IntelRelationshipReviewHistory.request_key == idempotency_key,
                )
            ).scalar_one_or_none()
            if prior is not None:
                if prior.request_hash != request_hash:
                    raise HTTPException(status_code=409, detail="Idempotency-Key was already used for a different decision.")
                return IntelRelationshipResponse.model_validate(rel)
        rel.review_status = payload.review_status
        rel.reviewed_by_user_id = current_user.id
        if payload.review_status == "CONFIRMED_BY_IO":
            rel.confidence_category = "CONFIRMED"
        append_relationship_review(
            db,
            relationship=rel,
            source_entity=source,
            target_entity=target,
            review_status=payload.review_status,
            reviewed_by_user_id=current_user.id,
            rationale=payload.rationale,
            request_key=idempotency_key,
            request_hash=request_hash if idempotency_key is not None else None,
        )
        record_audit_event(
            db,
            actor_user_id=current_user.id,
            action=f"RELATIONSHIP_{payload.review_status}",
            object_type="intel_entity_relationship",
            object_id=str(rel.id),
        )
        notify_case_users(db, case_id=rel.case_id, event_key=f"intel-review:relationship:{rel.id}:{payload.review_status}", kind="INTELLIGENCE_REVIEW_UPDATE",
            title="Intelligence relationship review updated", body=f"A suggested relationship was marked {payload.review_status}.",
            resource_path=f"/police/cases/{rel.case_id}/intelligence", actor_user_id=current_user.id)
        db.commit()
        db.refresh(rel)
        return IntelRelationshipResponse.model_validate(rel)


@router.get(
    "/cases/{case_id}/intelligence/relationship-review-history",
    response_model=list[IntelRelationshipReviewHistoryResponse],
)
def list_case_relationship_review_history(
    case_id: uuid.UUID,
    after_decision_number: int | None = Query(default=None, ge=0),
    limit: int = Query(default=200, ge=1, le=1000),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    stmt = select(IntelRelationshipReviewHistory).where(
        IntelRelationshipReviewHistory.case_id == case_id
    )
    if after_decision_number is not None:
        stmt = stmt.where(IntelRelationshipReviewHistory.decision_number > after_decision_number)
    rows = db.execute(
        stmt.order_by(IntelRelationshipReviewHistory.decision_number).limit(limit)
    ).scalars().all()
    return [IntelRelationshipReviewHistoryResponse.model_validate(row) for row in rows]


@router.get(
    "/cases/{case_id}/intelligence/relationships/{rel_id}/review-history",
    response_model=list[IntelRelationshipReviewHistoryResponse],
)
def get_relationship_review_history(
    case_id: uuid.UUID,
    rel_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    rel = db.execute(
        select(IntelEntityRelationship).where(
            IntelEntityRelationship.id == rel_id,
            IntelEntityRelationship.case_id == case_id,
        )
    ).scalar_one_or_none()
    if rel is None:
        raise HTTPException(status_code=404, detail="Relationship not found.")
    source = db.execute(select(IntelEntity).where(IntelEntity.id == rel.source_entity_id)).scalar_one()
    target = db.execute(select(IntelEntity).where(IntelEntity.id == rel.target_entity_id)).scalar_one()
    fingerprint, _, _ = relationship_fingerprint(case_id, rel.relationship_type, source, target)
    rows = db.execute(
        select(IntelRelationshipReviewHistory)
        .where(IntelRelationshipReviewHistory.case_id == case_id)
        .where(IntelRelationshipReviewHistory.relationship_fingerprint == fingerprint)
        .order_by(IntelRelationshipReviewHistory.decision_number)
    ).scalars().all()
    return [IntelRelationshipReviewHistoryResponse.model_validate(row) for row in rows]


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
    idempotency_key: uuid.UUID | None = Header(default=None, alias="Idempotency-Key"),
):
    item = db.execute(
        select(IntelGuidanceItem).where(IntelGuidanceItem.id == guidance_id)
    ).scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Guidance item not found.")
    case_id = item.case_id
    verify_io_case_access(db, case_id, current_user)
    stable_fingerprint = guidance_fingerprint(db, item)
    with case_lifecycle_lock(db, case_id) as locked_db:
        db = locked_db
        verify_io_case_access(db, case_id, current_user)
        item = db.execute(
            select(IntelGuidanceItem).where(
                IntelGuidanceItem.id == guidance_id,
                IntelGuidanceItem.case_id == case_id,
            )
        ).scalar_one_or_none()
        if item is None:
            item = find_guidance_item_by_fingerprint(db, case_id, stable_fingerprint)
        if item is None:
            raise HTTPException(status_code=404, detail="Guidance item no longer exists after intelligence rerun.")
        current_fingerprint = guidance_fingerprint(db, item)
        request_hash = _decision_request_hash(
            case_id=case_id,
            fingerprint=current_fingerprint,
            user_id=current_user.id,
            decision=payload.status,
            rationale=None,
        )
        if idempotency_key is not None:
            prior = db.execute(
                select(IntelGuidanceStatusHistory).where(
                    IntelGuidanceStatusHistory.case_id == case_id,
                    IntelGuidanceStatusHistory.request_key == idempotency_key,
                )
            ).scalar_one_or_none()
            if prior is not None:
                if prior.request_hash != request_hash:
                    raise HTTPException(status_code=409, detail="Idempotency-Key was already used for a different decision.")
                return IntelGuidanceResponse.model_validate(item)
        item.status = payload.status
        item.updated_by_user_id = current_user.id
        append_guidance_decision(
            db,
            item=item,
            reviewed_by_user_id=current_user.id,
            request_key=idempotency_key,
            request_hash=request_hash if idempotency_key is not None else None,
        )
        record_audit_event(
            db,
            actor_user_id=current_user.id,
            action=f"GUIDANCE_STATUS_{payload.status}",
            object_type="intel_guidance_item",
            object_id=str(item.id),
        )
        notify_case_users(db, case_id=item.case_id, event_key=f"intel-review:guidance:{item.id}:{payload.status}", kind="INTELLIGENCE_REVIEW_UPDATE",
            title="Investigation guidance reviewed", body=f"An intelligence guidance item was marked {payload.status}.",
            resource_path=f"/police/cases/{item.case_id}/intelligence", actor_user_id=current_user.id)
        db.commit()
        db.refresh(item)
        return IntelGuidanceResponse.model_validate(item)


@router.get(
    "/cases/{case_id}/intelligence/guidance-review-history",
    response_model=list[IntelGuidanceStatusHistoryResponse],
)
def list_guidance_review_history(
    case_id: uuid.UUID,
    after_decision_number: int | None = Query(default=None, ge=0),
    limit: int = Query(default=200, ge=1, le=1000),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    stmt = select(IntelGuidanceStatusHistory).where(IntelGuidanceStatusHistory.case_id == case_id)
    if after_decision_number is not None:
        stmt = stmt.where(IntelGuidanceStatusHistory.decision_number > after_decision_number)
    rows = db.execute(
        stmt.order_by(IntelGuidanceStatusHistory.decision_number).limit(limit)
    ).scalars().all()
    return [IntelGuidanceStatusHistoryResponse.model_validate(row) for row in rows]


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


@router.get(
    "/cases/{case_id}/intelligence/flow-suggestions",
    response_model=FlowSageSuggestionsResponse,
)
def get_case_flow_suggestions(
    case_id: uuid.UUID,
    top_k: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    """Return local model-generated leads for one authorized case, without writes."""
    verify_io_case_access(db, case_id, current_user)
    monitor_started = timed_start()
    artifact_directory = settings.FLOW_SAGE_ARTIFACT_DIR
    if not artifact_directory:
        record_inference("flowsage", success=False, latency_ms=elapsed_ms(monitor_started), unavailable=True)
        return FlowSageSuggestionsResponse(
            available=False,
            case_id=case_id,
            top_k=top_k,
            message="Local FlowSAGE model is not configured. Set FLOW_SAGE_ARTIFACT_DIR to a trained artifact directory.",
        )

    try:
        engine = FlowInferenceEngine.from_artifact(artifact_directory, top_k=top_k)
    except ArtifactCompatibilityError:
        record_inference("flowsage", success=False, latency_ms=elapsed_ms(monitor_started), unavailable=True)
        return FlowSageSuggestionsResponse(
            available=False,
            case_id=case_id,
            top_k=top_k,
            message="The configured local FlowSAGE model is missing or incompatible. Check the artifact files and versions.",
        )

    try:
        graph = build_flow_graph(db, case_id)
        if graph.case_id != str(case_id):
            raise InferenceInputError("model graph case reference did not match the authorized case")
        result = engine.infer(graph, top_k=top_k)
    except (InferenceInputError, ValueError, TypeError, RuntimeError):
        record_inference("flowsage", success=False, latency_ms=elapsed_ms(monitor_started))
        raise HTTPException(
            status_code=503,
            detail="Local FlowSAGE inference could not safely score this case. No investigation data was changed.",
        )
    except Exception:
        record_inference("flowsage", success=False, latency_ms=elapsed_ms(monitor_started))
        raise HTTPException(
            status_code=503,
            detail="Local FlowSAGE inference is temporarily unavailable. No investigation data was changed.",
        )

    record_inference("flowsage", success=True, latency_ms=elapsed_ms(monitor_started), candidate_count=result.candidates_scored)
    return FlowSageSuggestionsResponse(
        available=True,
        case_id=case_id,
        model_version=result.model_version,
        feature_schema_version=result.feature_schema_version,
        graph_snapshot_ref=result.graph_snapshot_ref,
        candidate_count=result.candidate_count,
        candidates_scored=result.candidates_scored,
        top_k=result.top_k,
        leads=[
            FlowSageLeadResponse(
                source=FlowSageNodeReferenceResponse(
                    node_id=lead.source.node_id, entity_type=lead.source.entity_type
                ),
                target=FlowSageNodeReferenceResponse(
                    node_id=lead.target.node_id, entity_type=lead.target.entity_type
                ),
                relationship_score=lead.relationship_score,
                evidence_provenance=FlowSageEvidenceProvenanceResponse(
                    source_event_ids=list(lead.evidence_provenance.source_event_ids),
                    source_evidence_ids=list(lead.evidence_provenance.source_evidence_ids),
                ),
                explanation=lead.explanation,
            )
            for lead in result.leads
        ],
    )


@router.get(
    "/cases/{case_id}/intelligence/lead-ranking-suggestions",
    response_model=LeadRankingSuggestionsResponse,
)
def get_case_lead_ranking_suggestions(
    case_id: uuid.UUID,
    top_k: int = Query(default=20, ge=1, le=API_MAX_TOP_K),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    """Return read-only LightGBM investigative suggestions for one authorized case."""
    verify_io_case_access(db, case_id, current_user)
    monitor_started = timed_start()
    artifact_directory = settings.LEAD_RANKER_ARTIFACT_DIR
    if not artifact_directory:
        record_inference("lead_ranker", success=False, latency_ms=elapsed_ms(monitor_started), unavailable=True)
        return LeadRankingSuggestionsResponse(
            available=False,
            case_id=case_id,
            top_k=top_k,
            message="Local lead-ranking model is not configured. Set LEAD_RANKER_ARTIFACT_DIR to a trained artifact directory.",
        )
    try:
        engine = LeadRankingInferenceEngine.from_artifact(artifact_directory)
    except ModelCompatibilityError:
        record_inference("lead_ranker", success=False, latency_ms=elapsed_ms(monitor_started), unavailable=True)
        return LeadRankingSuggestionsResponse(
            available=False,
            case_id=case_id,
            top_k=top_k,
            message="The configured local lead-ranking model is missing or incompatible. Check the artifact files and versions.",
        )

    try:
        graph = build_flow_graph(db, case_id)
        if graph.case_id != str(case_id):
            raise LeadRankingInferenceError("model graph case reference did not match the authorized case")
        result = engine.infer(graph, top_k=top_k)
    except (LeadRankingInferenceError, ValueError, TypeError, RuntimeError):
        record_inference("lead_ranker", success=False, latency_ms=elapsed_ms(monitor_started))
        raise HTTPException(
            status_code=503,
            detail="Local lead-ranking inference could not safely score this case. No investigation data was changed.",
        )
    except Exception:
        record_inference("lead_ranker", success=False, latency_ms=elapsed_ms(monitor_started))
        raise HTTPException(
            status_code=503,
            detail="Local lead-ranking inference is temporarily unavailable. No investigation data was changed.",
        )

    record_inference("lead_ranker", success=True, latency_ms=elapsed_ms(monitor_started),
                     candidate_count=result.ranking.candidates_scored,
                     feature_distribution=result.feature_distribution,
                     drift_threshold=settings.INTELLIGENCE_DRIFT_PSI_THRESHOLD)
    return LeadRankingSuggestionsResponse(
        available=True,
        case_id=case_id,
        model_version=result.model_version,
        model_artifact_sha256=result.model_artifact_sha256,
        feature_schema_version=result.feature_schema_version,
        graph_snapshot_ref=result.graph_snapshot_ref,
        candidate_count=result.ranking.candidates_received,
        candidates_scored=result.ranking.candidates_scored,
        candidate_set_truncated=result.ranking.candidate_set_truncated,
        top_k=result.ranking.top_k,
        suggestions=[
            LeadRankingSuggestionResponse(
                lead_fingerprint=lead.lead_fingerprint,
                source=LeadRankingNodeReferenceResponse(
                    node_id=lead.left_node_id, entity_type=lead.left_entity_type
                ),
                target=LeadRankingNodeReferenceResponse(
                    node_id=lead.right_node_id, entity_type=lead.right_entity_type
                ),
                relevance_score=lead.relevance_score,
                evidence_provenance=LeadRankingEvidenceProvenanceResponse(
                    source_event_ids=list(lead.provenance.source_event_ids),
                    source_evidence_ids=list(lead.provenance.source_evidence_ids),
                ),
                explanation=LeadRankingExplanationResponse(
                    contribution_space=lead.explanation["contribution_space"],
                    expected_value=lead.explanation["expected_value"],
                    raw_model_output=lead.explanation["raw_model_output"],
                    additivity_verified=lead.explanation["additivity_verified"],
                    positive_contributions=[
                        LeadRankingContributionResponse(**item)
                        for item in lead.explanation["positive_contributions"]
                    ],
                    negative_contributions=[
                        LeadRankingContributionResponse(**item)
                        for item in lead.explanation["negative_contributions"]
                    ],
                ),
                label=LEAD_LABEL,
            )
            for lead in result.leads
        ],
    )


def _lead_review_response(row: IntelLeadReviewHistory) -> LeadDispositionHistoryResponse:
    return LeadDispositionHistoryResponse(
        id=row.id,
        decision_number=row.decision_number,
        case_id=row.case_id,
        lead_fingerprint=row.lead_fingerprint,
        source_node_ref=row.source_node_ref,
        target_node_ref=row.target_node_ref,
        disposition=row.disposition,
        rationale=row.rationale,
        investigator_user_id=row.investigator_user_id,
        created_at=row.created_at,
        model_version=row.model_version,
        model_artifact_sha256=row.model_artifact_sha256,
        feature_schema_version=row.feature_schema_version,
        graph_snapshot_ref=row.graph_snapshot_ref,
        model_score=row.model_score,
        explanation_snapshot=row.explanation_snapshot,
        source_event_ids=row.source_event_ids,
        source_evidence_ids=row.source_evidence_ids,
    )


@router.post(
    "/cases/{case_id}/intelligence/lead-ranking-reviews",
    response_model=LeadDispositionHistoryResponse,
)
def record_lead_disposition(
    case_id: uuid.UUID,
    payload: LeadDispositionRequest,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
    idempotency_key: uuid.UUID = Header(alias="Idempotency-Key"),
):
    """Record an investigator assessment without changing relationships or evidence."""
    verify_io_case_access(db, case_id, current_user)
    try:
        fingerprint = lead_fingerprint(case_id, payload.source_node_ref, payload.target_node_ref)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Lead endpoints must be distinct and valid.") from exc
    if fingerprint != payload.lead_fingerprint:
        raise HTTPException(status_code=422, detail="Lead fingerprint does not match the submitted endpoints.")
    identity = LeadReviewSubmissionIdentity(
        case_id=case_id,
        source_node_ref=payload.source_node_ref,
        target_node_ref=payload.target_node_ref,
        graph_snapshot_ref=payload.graph_snapshot_ref,
        model_version=payload.model_version,
        model_artifact_sha256=payload.model_artifact_sha256,
        feature_schema_version=payload.feature_schema_version,
        disposition=payload.disposition,
        rationale=payload.rationale,
        investigator_user_id=current_user.id,
        request_key=idempotency_key,
    )
    with case_lifecycle_lock(db, case_id) as locked_db:
        db = locked_db
        verify_io_case_access(db, case_id, current_user)
        try:
            prior = check_idempotent_replay(db, identity=identity)
        except LeadReviewConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if prior is not None:
            return _lead_review_response(prior)

        artifact_directory = settings.LEAD_RANKER_ARTIFACT_DIR
        if not artifact_directory:
            raise HTTPException(status_code=409, detail="Lead-ranking model is unavailable. Refresh suggestions before recording a disposition.")
        try:
            engine = LeadRankingInferenceEngine.from_artifact(artifact_directory)
            graph = build_flow_graph(db, case_id)
            if graph.case_id != str(case_id):
                raise LeadRankingInferenceError("authorized case graph reference mismatch")
            result = engine.infer(graph, top_k=API_MAX_TOP_K)
        except ModelCompatibilityError as exc:
            raise HTTPException(status_code=409, detail="Lead-ranking model changed or is incompatible. Refresh suggestions.") from exc
        except (LeadRankingInferenceError, ValueError, TypeError, RuntimeError) as exc:
            raise HTTPException(status_code=503, detail="Lead-ranking suggestions could not be safely revalidated.") from exc

        if result.graph_snapshot_ref != payload.graph_snapshot_ref:
            raise HTTPException(status_code=409, detail="Case graph changed since these suggestions were loaded. Refresh suggestions.")
        if (
            result.model_version != payload.model_version
            or result.model_artifact_sha256 != payload.model_artifact_sha256
            or result.feature_schema_version != payload.feature_schema_version
        ):
            raise HTTPException(status_code=409, detail="Lead-ranking model changed since these suggestions were loaded. Refresh suggestions.")
        lead = next((item for item in result.leads if item.lead_fingerprint == fingerprint), None)
        if lead is None:
            raise HTTPException(status_code=409, detail="Lead is no longer in the current ranked suggestions. Refresh suggestions.")
        try:
            row, replayed = append_lead_disposition(
                db,
                identity=identity,
                model_score=lead.relevance_score,
                explanation_snapshot=lead.explanation,
                source_event_ids=list(lead.provenance.source_event_ids),
                source_evidence_ids=list(lead.provenance.source_evidence_ids),
            )
        except LeadReviewConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if not replayed:
            record_audit_event(
                db,
                actor_user_id=current_user.id,
                action=f"LEAD_DISPOSITION_{payload.disposition.upper()}",
                object_type="intel_lead_review_history",
                object_id=str(row.id),
            )
            notify_case_users(db, case_id=case_id, event_key=f"intel-review:lead:{row.id}", kind="INTELLIGENCE_REVIEW_UPDATE",
                title="Lead review updated", body=f"An advisory lead was marked {payload.disposition}.",
                resource_path=f"/police/cases/{case_id}/intelligence", actor_user_id=current_user.id)
        db.commit()
        db.refresh(row)
        return _lead_review_response(row)


@router.get(
    "/cases/{case_id}/intelligence/lead-ranking-review-history",
    response_model=list[LeadDispositionHistoryResponse],
)
def get_lead_disposition_history(
    case_id: uuid.UUID,
    lead_fingerprint_filter: str | None = Query(default=None, alias="lead_fingerprint", pattern="^[0-9a-f]{64}$"),
    limit: int = Query(default=200, ge=1, le=1000),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    rows = list_lead_disposition_history(
        db, case_id=case_id, fingerprint=lead_fingerprint_filter, limit=limit
    )
    return [_lead_review_response(row) for row in rows]


@router.get(
    "/cases/{case_id}/intelligence/unified-suggestions",
    response_model=UnifiedIntelligenceSuggestionsResponse,
)
def get_unified_intelligence_suggestions(
    case_id: uuid.UUID,
    top_k: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    """Fuse existing model suggestions in memory without changing either model API."""
    verify_io_case_access(db, case_id, current_user)
    monitor_started = timed_start()
    weights = FusionWeights(
        flow_sage=settings.INTELLIGENCE_FUSION_FLOW_SAGE_WEIGHT,
        lead_ranking=settings.INTELLIGENCE_FUSION_LEAD_RANKER_WEIGHT,
        score_disagreement_threshold=settings.INTELLIGENCE_FUSION_SCORE_DISAGREEMENT_THRESHOLD,
    )
    try:
        weights.validate()
    except ValueError as exc:
        raise HTTPException(status_code=503, detail="Unified intelligence fusion settings are invalid.") from exc

    flow_engine = None
    ranker_engine = None
    flow_status = FusionModelStatusResponse(available=False)
    ranker_status = FusionModelStatusResponse(available=False)
    if settings.FLOW_SAGE_ARTIFACT_DIR:
        try:
            flow_engine = FlowInferenceEngine.from_artifact(
                settings.FLOW_SAGE_ARTIFACT_DIR, top_k=top_k
            )
        except ArtifactCompatibilityError:
            record_inference("flowsage", success=False, latency_ms=0, unavailable=True)
            flow_status.message = "FlowSAGE artifact is missing or incompatible."
    else:
        record_inference("flowsage", success=False, latency_ms=0, unavailable=True)
        flow_status.message = "FLOW_SAGE_ARTIFACT_DIR is not configured."
    if settings.LEAD_RANKER_ARTIFACT_DIR:
        try:
            ranker_engine = LeadRankingInferenceEngine.from_artifact(
                settings.LEAD_RANKER_ARTIFACT_DIR
            )
        except ModelCompatibilityError:
            record_inference("lead_ranker", success=False, latency_ms=0, unavailable=True)
            ranker_status.message = "Lead-ranking artifact is missing or incompatible."
    else:
        record_inference("lead_ranker", success=False, latency_ms=0, unavailable=True)
        ranker_status.message = "LEAD_RANKER_ARTIFACT_DIR is not configured."

    if flow_engine is None and ranker_engine is None:
        record_inference("unified", success=False, latency_ms=elapsed_ms(monitor_started), unavailable=True)
        return UnifiedIntelligenceSuggestionsResponse(
            available=False,
            case_id=case_id,
            top_k=top_k,
            fusion_weights=FusionWeightsResponse(
                flow_sage=weights.flow_sage,
                lead_ranking=weights.lead_ranking,
                score_disagreement_threshold=weights.score_disagreement_threshold,
            ),
            flow_sage=flow_status,
            lead_ranking=ranker_status,
        )

    graph = build_flow_graph(db, case_id)
    if graph.case_id != str(case_id):
        raise HTTPException(status_code=503, detail="Unified inference could not safely verify the authorized case graph.")
    flow_result = None
    ranker_result = None
    if flow_engine is not None:
        model_started = timed_start()
        try:
            flow_result = flow_engine.infer(graph, top_k=top_k)
            record_inference("flowsage", success=True, latency_ms=elapsed_ms(model_started), candidate_count=flow_result.candidates_scored)
            flow_status = FusionModelStatusResponse(
                available=True,
                model_version=flow_result.model_version,
                feature_schema_version=flow_result.feature_schema_version,
                graph_snapshot_ref=flow_result.graph_snapshot_ref,
            )
        except Exception:
            record_inference("flowsage", success=False, latency_ms=elapsed_ms(model_started))
            flow_status = FusionModelStatusResponse(
                available=False,
                message="FlowSAGE inference is temporarily unavailable.",
            )
    if ranker_engine is not None:
        model_started = timed_start()
        try:
            ranker_result = ranker_engine.infer(graph, top_k=top_k)
            record_inference("lead_ranker", success=True, latency_ms=elapsed_ms(model_started),
                             candidate_count=ranker_result.ranking.candidates_scored,
                             feature_distribution=ranker_result.feature_distribution,
                             drift_threshold=settings.INTELLIGENCE_DRIFT_PSI_THRESHOLD)
            ranker_status = FusionModelStatusResponse(
                available=True,
                model_version=ranker_result.model_version,
                feature_schema_version=ranker_result.feature_schema_version,
                model_artifact_sha256=ranker_result.model_artifact_sha256,
                graph_snapshot_ref=ranker_result.graph_snapshot_ref,
            )
        except Exception:
            record_inference("lead_ranker", success=False, latency_ms=elapsed_ms(model_started))
            ranker_status = FusionModelStatusResponse(
                available=False,
                message="Lead-ranking inference is temporarily unavailable.",
            )

    flow_leads = flow_result.leads if flow_result is not None else ()
    ranker_leads = ranker_result.leads if ranker_result is not None else ()
    try:
        unified = fuse_model_suggestions(
            case_id=str(case_id),
            flow_sage_leads=flow_leads,
            lead_ranking_leads=ranker_leads,
            weights=weights,
            top_k=top_k,
        )
    except (TypeError, ValueError):
        raise HTTPException(status_code=503, detail="Unified intelligence fusion could not safely combine model suggestions.")
    snapshots_match = None
    if flow_result is not None and ranker_result is not None:
        snapshots_match = flow_result.graph_snapshot_ref == ranker_result.graph_snapshot_ref
    agreement_count = sum(lead.agreement_status == "AGREEMENT" for lead in unified)
    disagreement_count = sum(lead.agreement_status == "SCORE_DISAGREEMENT" for lead in unified)
    single_count = sum(lead.agreement_status in {"FLOW_SAGE_ONLY", "LEAD_RANKER_ONLY"} for lead in unified)
    record_fusion(agreement_count, disagreement_count, single_count)
    record_inference("unified", success=True, latency_ms=elapsed_ms(monitor_started), candidate_count=len(unified))
    return UnifiedIntelligenceSuggestionsResponse(
        available=flow_result is not None or ranker_result is not None,
        case_id=case_id,
        top_k=top_k,
        fusion_weights=FusionWeightsResponse(
            flow_sage=weights.flow_sage,
            lead_ranking=weights.lead_ranking,
            score_disagreement_threshold=weights.score_disagreement_threshold,
        ),
        graph_snapshots_match=snapshots_match,
        flow_sage=flow_status,
        lead_ranking=ranker_status,
        suggestions=[
            UnifiedLeadResponse(
                lead_fingerprint=lead.lead_fingerprint,
                source=LeadRankingNodeReferenceResponse(
                    node_id=lead.source_node_id, entity_type=lead.source_entity_type
                ),
                target=LeadRankingNodeReferenceResponse(
                    node_id=lead.target_node_id, entity_type=lead.target_entity_type
                ),
                fused_score=lead.fused_score,
                flow_sage_score=lead.flow_sage_score,
                lead_ranking_score=lead.lead_ranking_score,
                agreement_status=lead.agreement_status,
                flow_sage_explanation=lead.flow_sage_explanation,
                lead_ranking_explanation=(
                    LeadRankingExplanationResponse(**lead.lead_ranking_explanation)
                    if lead.lead_ranking_explanation is not None
                    else None
                ),
                flow_sage_provenance=UnifiedLeadProvenanceResponse(
                    source_event_ids=list(lead.flow_sage_source_event_ids),
                    source_evidence_ids=list(lead.flow_sage_source_evidence_ids),
                ),
                lead_ranking_provenance=UnifiedLeadProvenanceResponse(
                    source_event_ids=list(lead.lead_ranking_source_event_ids),
                    source_evidence_ids=list(lead.lead_ranking_source_evidence_ids),
                ),
                evidence_provenance=UnifiedLeadProvenanceResponse(
                    source_event_ids=list(lead.source_event_ids),
                    source_evidence_ids=list(lead.source_evidence_ids),
                ),
            )
            for lead in unified
        ],
    )
