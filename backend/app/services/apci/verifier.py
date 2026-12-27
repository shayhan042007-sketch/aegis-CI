"""Deterministic Claim Verifier & Canonical Hashing."""

import hashlib
import json
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.apci import ClaimVerificationRun, InvestigationClaim
from app.models.evidence import EvidenceRecord
from app.models.parsing import EvidenceProcessingRun
from app.services.apci.semantic_ceiling import RULE_CONFIG_VERSION, evaluate_semantic_ceiling

CLAIM_COMPUTATION_VERSION = "apci-claim-1.0.0"


def canonicalize_and_hash(payload: dict) -> str:
    """Deterministic canonical JSON serialization + SHA-256."""
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def verify_claim_reproducibility(
    db: Session,
    claim: InvestigationClaim,
    *,
    executed_by_user_id: uuid.UUID | None = None,
) -> ClaimVerificationRun:
    """Verify evidence existence, original SHA-256 hashes, processing runs, and semantic ceiling."""
    checks: dict[str, object] = {
        "evidence_links_present": len(claim.evidence_links) > 0,
        "evidence_hashes_match": True,
        "processing_runs_valid": True,
        "case_scope_valid": True,
        "assumptions_recorded": len(claim.assumptions) > 0,
        "semantic_ceiling_checked": True,
        "mismatches": [],
    }
    passed = True

    if not claim.evidence_links:
        passed = False
        checks["mismatches"].append("No source evidence links attached to claim.")

    for link in claim.evidence_links:
        ev = db.execute(
            select(EvidenceRecord).where(EvidenceRecord.id == link.evidence_id)
        ).scalar_one_or_none()
        if ev is None:
            passed = False
            checks["evidence_hashes_match"] = False
            checks["mismatches"].append(f"Missing evidence record {link.evidence_id}.")
            continue
        if ev.case_id != claim.case_id:
            passed = False
            checks["case_scope_valid"] = False
            checks["mismatches"].append(f"Evidence {ev.id} belongs to another case.")
        if ev.original_sha256 != link.evidence_sha256:
            passed = False
            checks["evidence_hashes_match"] = False
            checks["mismatches"].append(f"SHA-256 mismatch for evidence {ev.evidence_number}.")

        if link.processing_run_id:
            pr = db.execute(
                select(EvidenceProcessingRun).where(
                    EvidenceProcessingRun.id == link.processing_run_id
                )
            ).scalar_one_or_none()
            if pr is None or pr.case_id != claim.case_id:
                passed = False
                checks["processing_runs_valid"] = False
                checks["mismatches"].append(f"Invalid processing run {link.processing_run_id}.")

    ceiling_res = evaluate_semantic_ceiling(claim.claim_category, claim.claim_statement)
    if ceiling_res.violated:
        checks["semantic_ceiling_checked"] = False
        checks["mismatches"].append("Claim statement violates Semantic Ceiling rules.")
        passed = False

    canonical_input = {
        "claim_id": str(claim.id),
        "case_id": str(claim.case_id),
        "version": claim.current_version,
        "claim_category": claim.claim_category,
        "claim_type": claim.claim_type,
        "claim_statement": claim.claim_statement,
        "robustness": claim.robustness,
        "evidence_hashes": sorted([l.evidence_sha256 for l in claim.evidence_links]),
        "assumptions": sorted(
            [(str(a.id), a.category, a.status) for a in claim.assumptions]
        ),
    }
    output_hash = canonicalize_and_hash(canonical_input)

    vrun = ClaimVerificationRun(
        claim_id=claim.id,
        claim_version=claim.current_version,
        computation_version=CLAIM_COMPUTATION_VERSION,
        rule_config_version=RULE_CONFIG_VERSION,
        canonical_input=canonical_input,
        output_hash=output_hash,
        verification_passed=passed,
        checks_detail=checks,
        executed_by_user_id=executed_by_user_id,
    )
    db.add(vrun)
    db.flush()
    return vrun
