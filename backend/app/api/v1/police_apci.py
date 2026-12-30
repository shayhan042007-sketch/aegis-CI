import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.permissions import require_io, verify_io_case_access
from app.db.session import get_db
from app.models.apci import (
    AuvEvaluation,
    ClaimAssumption,
    ClaimIntelligenceReferenceHistory,
    ClaimStalenessHistory,
    InvestigationClaim,
)
from app.models.user import User
from app.schemas.apci import (
    AuvEvaluationDTO,
    ClaimDetailDTO,
    ClaimIntelligenceReferenceHistoryDTO,
    ClaimStalenessHistoryDTO,
    AcknowledgeClaimReassessmentRequest,
    ClaimSummaryDTO,
    ClaimVerificationRunDTO,
    CreateManualClaimRequest,
    InterpretationSweepDTO,
    UpdateAssumptionRequest,
)
from app.services.apci.auv import compute_auv_rankings
from app.services.apci.claim_engine import (
    _create_claim_with_proof,
    generate_claims_from_intelligence,
    acknowledge_claim_reassessment,
    reassess_claim_selective,
    update_assumption_status,
)
from app.services.apci.verifier import verify_claim_reproducibility
from app.services.intelligence.case_lock import case_lifecycle_lock

router = APIRouter(prefix="/police", tags=["police-apci"])


def _get_authorized_claim(db: Session, claim_id: uuid.UUID, user: User) -> InvestigationClaim:
    claim = db.execute(
        select(InvestigationClaim).where(InvestigationClaim.id == claim_id)
    ).scalar_one_or_none()
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found.")
    verify_io_case_access(db, claim.case_id, user)
    return claim


@router.post("/cases/{case_id}/apci/generate-claims", response_model=list[ClaimSummaryDTO])
def generate_apci_claims(
    case_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    with case_lifecycle_lock(db, case_id) as locked_db:
        db = locked_db
        verify_io_case_access(db, case_id, current_user)
        claims = generate_claims_from_intelligence(db, case_id, current_user.id)
        db.commit()
        # Materialize the response while the lock-bound Session is still open.
        # Its final rollback expires ORM state before FastAPI serializes it.
        response = [ClaimSummaryDTO.model_validate(claim) for claim in claims]
    return response


@router.get(
    "/apci/claims/{claim_id}/intelligence-reference-history",
    response_model=list[ClaimIntelligenceReferenceHistoryDTO],
)
def get_claim_intelligence_reference_history(
    claim_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    claim = _get_authorized_claim(db, claim_id, current_user)
    rows = db.execute(
        select(ClaimIntelligenceReferenceHistory)
        .where(ClaimIntelligenceReferenceHistory.claim_id == claim.id)
        .order_by(ClaimIntelligenceReferenceHistory.observed_at, ClaimIntelligenceReferenceHistory.id)
    ).scalars().all()
    return [ClaimIntelligenceReferenceHistoryDTO.model_validate(row) for row in rows]


@router.get(
    "/apci/claims/{claim_id}/staleness-history",
    response_model=list[ClaimStalenessHistoryDTO],
)
def get_claim_staleness_history(
    claim_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    claim = _get_authorized_claim(db, claim_id, current_user)
    rows = db.execute(
        select(ClaimStalenessHistory)
        .where(ClaimStalenessHistory.claim_id == claim.id)
        .order_by(ClaimStalenessHistory.created_at, ClaimStalenessHistory.id)
    ).scalars().all()
    return [ClaimStalenessHistoryDTO.model_validate(row) for row in rows]


@router.post(
    "/apci/claims/{claim_id}/acknowledge-reassessment",
    response_model=ClaimDetailDTO,
)
def acknowledge_reassessment(
    claim_id: uuid.UUID,
    payload: AcknowledgeClaimReassessmentRequest,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    claim = _get_authorized_claim(db, claim_id, current_user)
    with case_lifecycle_lock(db, claim.case_id) as locked_db:
        db = locked_db
        claim = _get_authorized_claim(db, claim_id, current_user)
        try:
            acknowledge_claim_reassessment(
                db,
                claim,
                rationale=payload.rationale,
                user_id=current_user.id,
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        db.commit()
        db.refresh(claim)
        return ClaimDetailDTO.model_validate(claim)


@router.post("/cases/{case_id}/apci/claims", response_model=ClaimDetailDTO, status_code=201)
def create_custom_apci_claim(
    case_id: uuid.UUID,
    payload: CreateManualClaimRequest,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    claim = _create_claim_with_proof(
        db,
        case_id=case_id,
        user_id=current_user.id,
        title=payload.title,
        proposed_statement=payload.proposed_statement,
        claim_category=payload.claim_category,
        claim_type=payload.claim_type,
        event_ids=payload.event_ids,
        assumptions_spec=[
            {
                "description": "Investigator-submitted claim requires verified supporting evidence.",
                "category": "INVESTIGATOR_HYPOTHESIS",
                "reason_required": "Manual claim submission.",
                "status": "UNRESOLVED",
                "impact_if_false": "Claim does not hold.",
                "evidence_needed_to_resolve": "Corroborating documentary evidence.",
            }
        ],
        alternatives=["Alternative innocent explanation not yet ruled out."],
        coverage_limitations=None,
        intel_refs=[],
    )
    db.commit()
    db.refresh(claim)
    return ClaimDetailDTO.model_validate(claim)


@router.get("/cases/{case_id}/apci/claims", response_model=list[ClaimSummaryDTO])
def list_case_claims(
    case_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    rows = (
        db.execute(
            select(InvestigationClaim)
            .where(InvestigationClaim.case_id == case_id)
            .order_by(desc(InvestigationClaim.created_at))
        )
        .scalars()
        .all()
    )
    return [ClaimSummaryDTO.model_validate(c) for c in rows]


@router.get("/apci/claims/{claim_id}", response_model=ClaimDetailDTO)
def get_claim_detail(
    claim_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    claim = _get_authorized_claim(db, claim_id, current_user)
    return ClaimDetailDTO.model_validate(claim)


@router.patch("/apci/assumptions/{assumption_id}", response_model=ClaimDetailDTO)
def patch_assumption_status(
    assumption_id: uuid.UUID,
    payload: UpdateAssumptionRequest,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    assumption = db.execute(
        select(ClaimAssumption).where(ClaimAssumption.id == assumption_id)
    ).scalar_one_or_none()
    if assumption is None:
        raise HTTPException(status_code=404, detail="Assumption not found.")
    verify_io_case_access(db, assumption.case_id, current_user)
    claim = update_assumption_status(
        db,
        assumption,
        new_status=payload.status,
        rationale=payload.rationale,
        user_id=current_user.id,
    )
    return ClaimDetailDTO.model_validate(claim)


@router.post("/apci/claims/{claim_id}/sweep", response_model=InterpretationSweepDTO)
def rerun_claim_sweep(
    claim_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    claim = _get_authorized_claim(db, claim_id, current_user)
    reassess_claim_selective(
        db,
        claim,
        change_reason="Manual Interpretation Sweep re-run requested by IO",
        user_id=current_user.id,
    )
    db.commit()
    db.refresh(claim)
    return InterpretationSweepDTO.model_validate(claim.sweeps[-1])


@router.post("/apci/claims/{claim_id}/verify", response_model=ClaimVerificationRunDTO)
def verify_claim_endpoint(
    claim_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    claim = _get_authorized_claim(db, claim_id, current_user)
    vrun = verify_claim_reproducibility(db, claim, executed_by_user_id=current_user.id)
    db.commit()
    db.refresh(vrun)
    return ClaimVerificationRunDTO.model_validate(vrun)


@router.post("/cases/{case_id}/apci/auv", response_model=list[AuvEvaluationDTO])
def compute_case_auv(
    case_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    evals = compute_auv_rankings(db, case_id)
    return [AuvEvaluationDTO.model_validate(e) for e in evals]


@router.get("/cases/{case_id}/apci/auv", response_model=list[AuvEvaluationDTO])
def list_case_auv(
    case_id: uuid.UUID,
    current_user: User = Depends(require_io),
    db: Session = Depends(get_db),
):
    verify_io_case_access(db, case_id, current_user)
    rows = (
        db.execute(
            select(AuvEvaluation)
            .where(AuvEvaluation.case_id == case_id)
            .order_by(desc(AuvEvaluation.auv_score))
        )
        .scalars()
        .all()
    )
    return [AuvEvaluationDTO.model_validate(e) for e in rows]
