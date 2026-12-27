"""Module 3: Deterministic Pattern Detection using Pandas and NetworkX."""

import uuid
from decimal import Decimal

import networkx as nx
import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.intelligence import IntelPattern
from app.models.parsing import CoverageManifest, DuplicateCandidate, NormalizedEvent

NODAL_ESCROW_KEYWORDS = ("NODAL", "ESCROW", "GATEWAY", "MERCHANT", "SETTLEMENT", "RAZORPAY", "PAYTM")


def run_pattern_detection(
    db: Session,
    case_id: uuid.UUID,
    *,
    repeat_contact_threshold: int = 2,
) -> dict:
    """Detect deterministic investigative patterns without inventing data or assigning guilt."""
    db.execute(delete(IntelPattern).where(IntelPattern.case_id == case_id))
    db.flush()

    events = (
        db.execute(
            select(NormalizedEvent).where(NormalizedEvent.case_id == case_id)
        )
        .scalars()
        .all()
    )
    dup_ids = set(
        db.execute(
            select(DuplicateCandidate.event_id).where(DuplicateCandidate.case_id == case_id)
        )
        .scalars()
        .all()
    )
    active_events = [e for e in events if e.id not in dup_ids]
    manifests = (
        db.execute(select(CoverageManifest).where(CoverageManifest.case_id == case_id))
        .scalars()
        .all()
    )

    patterns: list[IntelPattern] = []

    # 1. Repeated communication frequency (Pandas + NetworkX)
    cdr_rows = [
        {
            "event_id": str(e.id),
            "evidence_id": str(e.evidence_id),
            "src": e.primary_identifier_norm,
            "dst": e.secondary_identifier_norm,
        }
        for e in active_events
        if e.record_type == "CDR" and e.primary_identifier_norm and e.secondary_identifier_norm
    ]
    if cdr_rows:
        df_cdr = pd.DataFrame(cdr_rows)
        grouped = df_cdr.groupby(["src", "dst"]).agg(
            call_count=("event_id", "count"),
            event_ids=("event_id", list),
            evidence_ids=("evidence_id", lambda s: list(set(s))),
        )
        for (src, dst), row in grouped.iterrows():
            if row["call_count"] >= repeat_contact_threshold:
                patterns.append(
                    IntelPattern(
                        case_id=case_id,
                        pattern_type="REPEATED_CONTACT",
                        title=f"Repeated communication ({row['call_count']}x) between {src} and {dst}",
                        explanation=f"Observed {row['call_count']} non-duplicate CDR events from {src} to {dst}.",
                        alternative_explanations="Legitimate personal, business, or customer-support calls.",
                        limitations="Frequency alone does not indicate unlawful coordination.",
                        severity_hint="MEDIUM",
                        threshold_config={"repeat_contact_threshold": repeat_contact_threshold},
                        triggering_event_ids=row["event_ids"],
                        source_evidence_ids=row["evidence_ids"],
                    )
                )

    # 2. Financial transfer graph patterns (NetworkX) + Nodal/Escrow + Proportionality
    fin_events = [e for e in active_events if e.record_type in {"BANK", "UPI"}]
    if fin_events:
        g = nx.DiGraph()
        for e in fin_events:
            if e.primary_identifier_norm and e.secondary_identifier_norm:
                g.add_edge(
                    e.primary_identifier_norm,
                    e.secondary_identifier_norm,
                    event_id=str(e.id),
                    evidence_id=str(e.evidence_id),
                )

        # Common beneficiary / multi-source fan-in
        for node, in_deg in g.in_degree():
            if in_deg >= 2:
                in_edges = list(g.in_edges(node, data=True))
                patterns.append(
                    IntelPattern(
                        case_id=case_id,
                        pattern_type="COMMON_BENEFICIARY",
                        title=f"Multiple sources ({in_deg}) linked to account/UPI {node}",
                        explanation=f"{in_deg} distinct source accounts/VPAs transferred funds to {node}.",
                        alternative_explanations="Merchant, nodal, escrow, or shared family account.",
                        limitations="Account structure alone does not prove mule status.",
                        severity_hint="HIGH",
                        threshold_config={"min_in_degree": 2},
                        triggering_event_ids=[d["event_id"] for _, _, d in in_edges],
                        source_evidence_ids=list({d["evidence_id"] for _, _, d in in_edges}),
                    )
                )

        # Nodal / Escrow narration review & Large-balance proportionality check
        for e in fin_events:
            payload = e.normalized_payload or {}
            narration = str(payload.get("narration") or "").upper()
            if any(kw in narration for kw in NODAL_ESCROW_KEYWORDS):
                patterns.append(
                    IntelPattern(
                        case_id=case_id,
                        pattern_type="NODAL_ESCROW_REVIEW",
                        title=f"Nodal / escrow / gateway narration observed ({e.source_record_id or 'Bank Row'})",
                        explanation=(
                            f"Bank narration '{payload.get('narration')}' contains nodal/escrow/gateway "
                            "terminology requiring legitimate-merchant verification."
                        ),
                        alternative_explanations="Legitimate payment aggregator, escrow, or merchant settlement account.",
                        limitations="Do not automatically classify nodal/escrow accounts as fraudulent.",
                        severity_hint="MEDIUM",
                        threshold_config={"keywords": list(NODAL_ESCROW_KEYWORDS)},
                        triggering_event_ids=[str(e.id)],
                        source_evidence_ids=[str(e.evidence_id)],
                    )
                )

            bal_str = payload.get("balance")
            if bal_str and e.amount_decimal and e.amount_decimal > Decimal("0"):
                bal = Decimal(str(bal_str))
                if bal >= e.amount_decimal * Decimal("10"):
                    patterns.append(
                        IntelPattern(
                            case_id=case_id,
                            pattern_type="BALANCE_PROPORTIONALITY_NOTICE",
                            title=f"Large account balance ({e.currency or ''} {bal}) vs linked transfer ({e.amount_decimal})",
                            explanation=(
                                f"Account balance ({bal}) is more than 10x the linked transaction amount "
                                f"({e.amount_decimal})."
                            ),
                            alternative_explanations="High-volume commercial or legitimate operational account.",
                            limitations=(
                                "Do not assume the entire account balance is connected to the disputed "
                                "transaction; any lien/freeze review requires legal proportionality."
                            ),
                            severity_hint="HIGH",
                            threshold_config={"balance_to_txn_ratio": 10},
                            triggering_event_ids=[str(e.id)],
                            source_evidence_ids=[str(e.evidence_id)],
                        )
                    )

    # 3. Missing coverage / gap awareness
    for m in manifests:
        if m.detected_gaps:
            patterns.append(
                IntelPattern(
                    case_id=case_id,
                    pattern_type="COVERAGE_GAP_LIMITATION",
                    title=f"Evidence coverage gap detected ({len(m.detected_gaps)} interval(s))",
                    explanation=(
                        f"Coverage manifest reports {len(m.detected_gaps)} multi-day gap(s) in "
                        f"evidence {m.evidence_id}."
                    ),
                    alternative_explanations="Incomplete provider export or unrequested date window.",
                    limitations="Missing records do NOT prove that no communication or activity occurred.",
                    severity_hint="HIGH",
                    threshold_config={"gap_hours_threshold": 48},
                    triggering_event_ids=[],
                    source_evidence_ids=[str(m.evidence_id)],
                )
            )

    db.add_all(patterns)
    db.flush()
    return {
        "patterns_detected": len(patterns),
        "duplicate_events_excluded": len(dup_ids),
    }
