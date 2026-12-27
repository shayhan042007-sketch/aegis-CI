"""Module 2: Deterministic Cross-Record Correlation (CGNAT, Timezone & Tower aware)."""

import uuid
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.intelligence import IntelCorrelation
from app.models.parsing import DuplicateCandidate, NormalizedEvent

DEFAULT_TIME_WINDOW_MINUTES = 60


def run_cross_record_correlation(
    db: Session,
    case_id: uuid.UUID,
    *,
    time_window_minutes: int = DEFAULT_TIME_WINDOW_MINUTES,
) -> dict:
    """Correlate telecom, financial, and IPDR events with strict CGNAT and timezone provenance checks."""
    db.execute(delete(IntelCorrelation).where(IntelCorrelation.case_id == case_id))
    db.flush()

    events = (
        db.execute(
            select(NormalizedEvent)
            .where(NormalizedEvent.case_id == case_id)
            .order_by(NormalizedEvent.source_row_number)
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

    cdrs = [e for e in active_events if e.record_type == "CDR"]
    ipdrs = [e for e in active_events if e.record_type == "IPDR"]
    fin_events = [e for e in active_events if e.record_type in {"BANK", "UPI"}]
    towers = {e.primary_identifier_norm: e for e in active_events if e.record_type == "TOWER" and e.primary_identifier_norm}

    correlations: list[IntelCorrelation] = []
    window = timedelta(minutes=time_window_minutes)

    # 1. Communication around financial transactions (strictly respecting timezone uncertainty)
    for cdr in cdrs:
        for fin in fin_events:
            if cdr.timestamp_uncertain or fin.timestamp_uncertain:
                correlations.append(
                    IntelCorrelation(
                        case_id=case_id,
                        correlation_type="CALL_NEAR_TXN",
                        title="Unverified temporal link: uncertain timezone",
                        explanation=(
                            f"CDR row #{cdr.source_row_number} and {fin.record_type} row #{fin.source_row_number} "
                            "cannot be reliably sequenced because at least one timestamp has an ambiguous/missing timezone."
                        ),
                        attribution_grade="GRADE_C_UNCERTAIN",
                        limitations="Timezone provenance missing; UTC/IST alignment not assumed.",
                        time_window_minutes=time_window_minutes,
                        is_timezone_uncertain=True,
                        source_event_ids=[str(cdr.id), str(fin.id)],
                        source_evidence_ids=[str(cdr.evidence_id), str(fin.evidence_id)],
                        metadata_json={"cdr_raw_ts": cdr.original_timestamp_raw, "fin_raw_ts": fin.original_timestamp_raw},
                    )
                )
                continue

            if cdr.normalized_timestamp_utc and fin.normalized_timestamp_utc:
                diff = fin.normalized_timestamp_utc - cdr.normalized_timestamp_utc
                if abs(diff) <= window:
                    seq = "preceded" if diff.total_seconds() >= 0 else "followed"
                    correlations.append(
                        IntelCorrelation(
                            case_id=case_id,
                            correlation_type="CALL_NEAR_TXN",
                            title=f"Call {seq} {fin.record_type} transaction within {time_window_minutes}m",
                            explanation=(
                                f"Call ({cdr.primary_identifier_norm} -> {cdr.secondary_identifier_norm}) at "
                                f"{cdr.normalized_timestamp_utc.isoformat()} {seq} {fin.record_type} event "
                                f"({fin.currency or ''} {fin.amount_decimal or ''}) at {fin.normalized_timestamp_utc.isoformat()}."
                            ),
                            attribution_grade="GRADE_A_EXACT",
                            limitations="Temporal proximity is sequence/correlation only, not proof of causation.",
                            time_window_minutes=time_window_minutes,
                            is_timezone_uncertain=False,
                            source_event_ids=[str(cdr.id), str(fin.id)],
                            source_evidence_ids=[str(cdr.evidence_id), str(fin.evidence_id)],
                            metadata_json={"delta_seconds": int(diff.total_seconds())},
                        )
                    )

    # 2. CGNAT-aware IP attribution
    ip_groups: dict[str, list[NormalizedEvent]] = {}
    for ipdr in ipdrs:
        if ipdr.ip_address_norm:
            ip_groups.setdefault(ipdr.ip_address_norm, []).append(ipdr)

    for ip_addr, group in ip_groups.items():
        has_missing_port = any(g.source_port is None for g in group)
        subs = sorted({g.primary_identifier_norm for g in group if g.primary_identifier_norm})
        if has_missing_port:
            correlations.append(
                IntelCorrelation(
                    case_id=case_id,
                    correlation_type="SHARED_IP_CGNAT",
                    title=f"Limited CGNAT IP attribution for {ip_addr} (source port missing)",
                    explanation=(
                        f"Public IP {ip_addr} appears in {len(group)} IPDR session(s) across {len(subs)} subscriber(s), "
                        "but source-port mapping is missing."
                    ),
                    attribution_grade="GRADE_B_CANDIDATE_POOL",
                    limitations="CGNAT shares public IPs across many subscribers; without source port, single-subscriber attribution is invalid.",
                    source_event_ids=[str(g.id) for g in group],
                    source_evidence_ids=list({str(g.evidence_id) for g in group}),
                    metadata_json={"candidate_count": len(subs), "public_ip": ip_addr},
                )
            )
        else:
            correlations.append(
                IntelCorrelation(
                    case_id=case_id,
                    correlation_type="SHARED_IP_CGNAT",
                    title=f"Port-attributed IP session(s) for {ip_addr}",
                    explanation=f"Public IP {ip_addr} has source-port attribution across {len(group)} session(s).",
                    attribution_grade="GRADE_A_EXACT",
                    limitations="Attribution relies on ISP CGNAT logs being accurate and clock-synchronized.",
                    source_event_ids=[str(g.id) for g in group],
                    source_evidence_ids=list({str(g.evidence_id) for g in group}),
                    metadata_json={"candidate_count": len(subs), "public_ip": ip_addr},
                )
            )

    # 3. Tower / location overlap (avoid treating busy-market tower as unique ID)
    tower_calls: dict[str, list[NormalizedEvent]] = {}
    for cdr in cdrs:
        cell_id = (cdr.normalized_payload or {}).get("cell_id")
        if cell_id:
            tower_calls.setdefault(cell_id, []).append(cdr)

    for cell_id, cell_events in tower_calls.items():
        distinct_numbers = sorted({e.primary_identifier_norm for e in cell_events if e.primary_identifier_norm})
        if len(distinct_numbers) >= 2:
            tower_rec = towers.get(cell_id)
            loc_desc = (tower_rec.normalized_payload or {}).get("location_description", "") if tower_rec else ""
            correlations.append(
                IntelCorrelation(
                    case_id=case_id,
                    correlation_type="TOWER_OVERLAP",
                    title=f"Cell tower overlap at {cell_id} ({len(distinct_numbers)} numbers)",
                    explanation=(
                        f"{len(distinct_numbers)} distinct numbers observed at cell {cell_id}"
                        + (f" ({loc_desc})" if loc_desc else "")
                        + "."
                    ),
                    attribution_grade="GRADE_B_CANDIDATE_POOL",
                    limitations=(
                        "Cell tower sector coverage is not precise GPS positioning; busy-market towers serve "
                        "large unrelated crowds and cannot uniquely identify or co-locate individuals."
                    ),
                    source_event_ids=[str(e.id) for e in cell_events] + ([str(tower_rec.id)] if tower_rec else []),
                    source_evidence_ids=list({str(e.evidence_id) for e in cell_events}),
                    metadata_json={"cell_id": cell_id, "distinct_numbers": distinct_numbers},
                )
            )

    db.add_all(correlations)
    db.flush()
    return {
        "correlations_created": len(correlations),
        "timezone_uncertain_count": sum(1 for c in correlations if c.is_timezone_uncertain),
        "cgnat_limited_count": sum(1 for c in correlations if c.correlation_type == "SHARED_IP_CGNAT" and c.attribution_grade != "GRADE_A_EXACT"),
    }
