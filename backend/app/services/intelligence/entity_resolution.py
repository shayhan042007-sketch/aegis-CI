"""Module 1: Deterministic Entity Resolution & Identity Lifecycle Ledger."""

import re
import uuid
from datetime import datetime
from decimal import Decimal

from rapidfuzz import fuzz
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.intelligence import (
    IntelEntity,
    IntelEntityIdentifier,
    IntelEntityRelationship,
    IntelIdentityWindow,
)
from app.models.parsing import DuplicateCandidate, NormalizedEvent
from app.services.intelligence.review_history import (
    archive_current_relationship_reviews,
    restore_relationship_reviews,
)

NAME_MATCH_THRESHOLD = 72.0


def _normalize_name_for_fuzzy(name: str) -> str:
    """Normalize Tamil/English name variants and initials for candidate scoring."""
    cleaned = re.sub(r"[.\-_]+", " ", name.upper())
    tokens = [t for t in cleaned.split() if t]
    # Put longer tokens first so "R. Karthik" and "Karthik R" compare fairly
    tokens.sort(key=lambda t: (-len(t), t))
    return " ".join(tokens)


def run_entity_resolution(
    db: Session,
    case_id: uuid.UUID,
    *,
    name_threshold: float = NAME_MATCH_THRESHOLD,
) -> dict:
    """Deterministically resolve entities, build Identity Lifecycle Ledger, and propose candidate links."""
    # Archive existing IO decisions before replacing generated relationship rows.
    archive_current_relationship_reviews(db, case_id)

    # Other intelligence result tables remain current-view tables; analysis runs
    # archive their complete pre/post state before this replacement begins.
    # Clear prior generated intelligence for idempotent re-runs on this case.
    db.execute(delete(IntelEntityRelationship).where(IntelEntityRelationship.case_id == case_id))
    db.execute(delete(IntelIdentityWindow).where(IntelIdentityWindow.case_id == case_id))
    db.execute(delete(IntelEntityIdentifier).where(IntelEntityIdentifier.case_id == case_id))
    db.execute(delete(IntelEntity).where(IntelEntity.case_id == case_id))
    db.flush()

    events = (
        db.execute(
            select(NormalizedEvent)
            .where(NormalizedEvent.case_id == case_id)
            .order_by(NormalizedEvent.created_at)
        )
        .scalars()
        .all()
    )
    evidence_by_event_id = {str(event.id): str(event.evidence_id) for event in events}

    # Identify confirmed/pending duplicate event IDs so we don't treat duplicates as independent
    dup_event_ids = set(
        db.execute(
            select(DuplicateCandidate.event_id).where(DuplicateCandidate.case_id == case_id)
        )
        .scalars()
        .all()
    )

    entities_by_key: dict[tuple[str, str], IntelEntity] = {}
    identifier_rows: list[IntelEntityIdentifier] = []

    def _get_or_create_entity(
        entity_type: str,
        canonical: str,
        display_name: str,
        confidence: str,
        event: NormalizedEvent,
        raw_val: str,
        id_type: str,
    ) -> IntelEntity:
        key = (entity_type, canonical)
        ent = entities_by_key.get(key)
        ev_id_str = str(event.id)
        if ent is None:
            ent = IntelEntity(
                case_id=case_id,
                entity_type=entity_type,
                canonical_value=canonical,
                display_name=display_name,
                confidence_category=confidence,
                source_event_ids=[ev_id_str],
                metadata_json={"record_types": [event.record_type]},
            )
            db.add(ent)
            db.flush()
            entities_by_key[key] = ent
        else:
            if ev_id_str not in ent.source_event_ids:
                ent.source_event_ids = [*ent.source_event_ids, ev_id_str]
            rtypes = ent.metadata_json.get("record_types", [])
            if event.record_type not in rtypes:
                ent.metadata_json = {**ent.metadata_json, "record_types": [*rtypes, event.record_type]}

        identifier_rows.append(
            IntelEntityIdentifier(
                case_id=case_id,
                entity_id=ent.id,
                identifier_type=id_type,
                raw_value=raw_val[:255],
                normalized_value=canonical[:255],
                source_evidence_id=event.evidence_id,
                source_event_id=event.id,
                source_row_number=event.source_row_number,
            )
        )
        return ent

    relationships: list[IntelEntityRelationship] = []
    windows_by_number: dict[str, list[IntelIdentityWindow]] = {}
    person_entities: list[IntelEntity] = []

    for ev in events:
        if ev.id in dup_event_ids:
            continue

        if ev.record_type == "CDR":
            if ev.primary_identifier_norm:
                e1 = _get_or_create_entity(
                    "PHONE",
                    ev.primary_identifier_norm,
                    ev.primary_identifier_norm,
                    "CONFIRMED",
                    ev,
                    ev.primary_identifier_raw or ev.primary_identifier_norm,
                    "PHONE",
                )
            if ev.secondary_identifier_norm:
                e2 = _get_or_create_entity(
                    "PHONE",
                    ev.secondary_identifier_norm,
                    ev.secondary_identifier_norm,
                    "CONFIRMED",
                    ev,
                    ev.secondary_identifier_raw or ev.secondary_identifier_norm,
                    "PHONE",
                )
            if ev.primary_identifier_norm and ev.secondary_identifier_norm:
                relationships.append(
                    IntelEntityRelationship(
                        case_id=case_id,
                        source_entity_id=e1.id,
                        target_entity_id=e2.id,
                        relationship_type="CALLED",
                        confidence_category="CONFIRMED",
                        match_score=Decimal("100.00"),
                        is_inferred=False,
                        review_status="CONFIRMED_BY_IO",
                        explanation=f"Direct CDR call observation (row #{ev.source_row_number}).",
                        limitations="Subscriber is not automatically proven to be the physical handset user.",
                        source_event_ids=[str(ev.id)],
                        source_evidence_ids=[str(ev.evidence_id)],
                    )
                )
            imei = (ev.normalized_payload or {}).get("imei")
            if imei and ev.primary_identifier_norm:
                dev = _get_or_create_entity("DEVICE", imei, f"IMEI {imei}", "CONFIRMED", ev, imei, "IMEI")
                relationships.append(
                    IntelEntityRelationship(
                        case_id=case_id,
                        source_entity_id=e1.id,
                        target_entity_id=dev.id,
                        relationship_type="ASSOCIATED_WITH",
                        confidence_category="CONFIRMED",
                        match_score=Decimal("100.00"),
                        is_inferred=False,
                        explanation=f"IMEI {imei} observed with MSISDN {ev.primary_identifier_norm} in CDR row #{ev.source_row_number}.",
                        source_event_ids=[str(ev.id)],
                        source_evidence_ids=[str(ev.evidence_id)],
                    )
                )

        elif ev.record_type == "CAF":
            if ev.primary_identifier_norm and ev.secondary_identifier_norm:
                phone_ent = _get_or_create_entity(
                    "PHONE",
                    ev.primary_identifier_norm,
                    ev.primary_identifier_norm,
                    "CONFIRMED",
                    ev,
                    ev.primary_identifier_raw or ev.primary_identifier_norm,
                    "PHONE",
                )
                holder_key = f"{ev.secondary_identifier_norm}::{ev.source_record_id or ev.id}"
                person_ent = _get_or_create_entity(
                    "PERSON_CANDIDATE",
                    holder_key,
                    ev.secondary_identifier_norm,
                    "PROBABLE",
                    ev,
                    ev.secondary_identifier_raw or ev.secondary_identifier_norm,
                    "SUBSCRIBER_NAME",
                )
                person_entities.append(person_ent)

                payload = ev.normalized_payload or {}
                deact_iso = payload.get("deactivation_utc")
                valid_to = datetime.fromisoformat(deact_iso) if deact_iso else None
                valid_from = ev.normalized_timestamp_utc

                win = IntelIdentityWindow(
                    case_id=case_id,
                    identifier_type="PHONE",
                    identifier_value=ev.primary_identifier_norm,
                    holder_entity_id=person_ent.id,
                    holder_name=ev.secondary_identifier_norm,
                    valid_from=valid_from,
                    valid_to=valid_to,
                    is_reissued_conflict=False,
                    confidence_category="CONFIRMED",
                    source_event_id=ev.id,
                    source_evidence_id=ev.evidence_id,
                )
                db.add(win)
                windows_by_number.setdefault(ev.primary_identifier_norm, []).append(win)

                relationships.append(
                    IntelEntityRelationship(
                        case_id=case_id,
                        source_entity_id=phone_ent.id,
                        target_entity_id=person_ent.id,
                        relationship_type="REGISTERED_TO",
                        confidence_category="CONFIRMED",
                        match_score=Decimal("100.00"),
                        is_inferred=False,
                        explanation=f"CAF {ev.source_record_id or 'record'} lists subscriber '{ev.secondary_identifier_norm}' for {ev.primary_identifier_norm}.",
                        limitations="Registered subscriber during validity window; does not prove physical handset possession.",
                        source_event_ids=[str(ev.id)],
                        source_evidence_ids=[str(ev.evidence_id)],
                    )
                )

        elif ev.record_type == "IPDR":
            if ev.primary_identifier_norm and ev.ip_address_norm:
                sub_ent = _get_or_create_entity(
                    "PERSON_CANDIDATE",
                    f"SUB::{ev.primary_identifier_norm}",
                    ev.primary_identifier_norm,
                    "PROBABLE",
                    ev,
                    ev.primary_identifier_raw or ev.primary_identifier_norm,
                    "SUBSCRIBER_ID",
                )
                ip_ent = _get_or_create_entity(
                    "IP_ADDRESS",
                    ev.ip_address_norm,
                    ev.ip_address_norm,
                    "CONFIRMED",
                    ev,
                    ev.ip_address_raw or ev.ip_address_norm,
                    "PUBLIC_IP",
                )
                cgnat_note = (
                    "Source port missing; shared CGNAT IP cannot uniquely identify subscriber."
                    if ev.source_port is None
                    else f"Source port {ev.source_port} present."
                )
                relationships.append(
                    IntelEntityRelationship(
                        case_id=case_id,
                        source_entity_id=sub_ent.id,
                        target_entity_id=ip_ent.id,
                        relationship_type="USED_IP",
                        confidence_category="WEAK_CANDIDATE" if ev.source_port is None else "CONFIRMED",
                        match_score=Decimal("50.00") if ev.source_port is None else Decimal("95.00"),
                        is_inferred=ev.source_port is None,
                        explanation=f"IPDR row #{ev.source_row_number} associates {ev.primary_identifier_norm} with public IP {ev.ip_address_norm}.",
                        limitations=cgnat_note,
                        source_event_ids=[str(ev.id)],
                        source_evidence_ids=[str(ev.evidence_id)],
                    )
                )

        elif ev.record_type in {"BANK", "UPI"}:
            if ev.primary_identifier_norm and ev.secondary_identifier_norm:
                t_type = "UPI" if ev.record_type == "UPI" else "BANK_ACCOUNT"
                src_ent = _get_or_create_entity(
                    t_type,
                    ev.primary_identifier_norm,
                    ev.primary_identifier_norm,
                    "CONFIRMED",
                    ev,
                    ev.primary_identifier_raw or ev.primary_identifier_norm,
                    t_type,
                )
                dst_ent = _get_or_create_entity(
                    t_type,
                    ev.secondary_identifier_norm,
                    ev.secondary_identifier_norm,
                    "CONFIRMED",
                    ev,
                    ev.secondary_identifier_raw or ev.secondary_identifier_norm,
                    t_type,
                )
                relationships.append(
                    IntelEntityRelationship(
                        case_id=case_id,
                        source_entity_id=src_ent.id,
                        target_entity_id=dst_ent.id,
                        relationship_type="TRANSFERRED_TO",
                        confidence_category="CONFIRMED",
                        match_score=Decimal("100.00"),
                        is_inferred=False,
                        explanation=f"{ev.record_type} transaction {ev.source_record_id or ''} ({ev.currency or ''} {ev.amount_decimal or ''}).",
                        limitations="Financial transfer record does not by itself establish account ownership or intent.",
                        source_event_ids=[str(ev.id)],
                        source_evidence_ids=[str(ev.evidence_id)],
                    )
                )

        elif ev.record_type == "TOWER":
            if ev.primary_identifier_norm:
                _get_or_create_entity(
                    "CELL_TOWER",
                    ev.primary_identifier_norm,
                    f"Cell {ev.primary_identifier_norm}",
                    "CONFIRMED",
                    ev,
                    ev.primary_identifier_raw or ev.primary_identifier_norm,
                    "CELL_ID",
                )

    # Detect reissued numbers & overlapping/conflicting validity periods in Identity Lifecycle Ledger
    reissue_conflicts = 0
    for num, win_list in windows_by_number.items():
        if len(win_list) > 1:
            distinct_holders = {w.holder_name.strip().upper() for w in win_list}
            if len(distinct_holders) > 1:
                reissue_conflicts += 1
                for w in win_list:
                    w.is_reissued_conflict = True
                    w.conflict_note = (
                        f"Number {num} has {len(win_list)} CAF records across distinct subscribers "
                        f"({', '.join(sorted(distinct_holders))}). Do not merge historical and current owners."
                    )

    # RapidFuzz Tamil/English/initial candidate name matching (never auto-merged)
    candidate_name_links = 0
    seen_pairs: set[tuple[uuid.UUID, uuid.UUID]] = set()
    for i in range(len(person_entities)):
        for j in range(i + 1, len(person_entities)):
            p1, p2 = person_entities[i], person_entities[j]
            if p1.id == p2.id:
                continue
            pair = (min(p1.id, p2.id), max(p1.id, p2.id))
            if pair in seen_pairs:
                continue
            n1 = _normalize_name_for_fuzzy(p1.display_name)
            n2 = _normalize_name_for_fuzzy(p2.display_name)
            score = fuzz.token_set_ratio(n1, n2)
            if score >= name_threshold:
                seen_pairs.add(pair)
                candidate_name_links += 1
                conf = "PROBABLE" if score >= 88 else "WEAK_CANDIDATE"
                source_event_ids = sorted({*p1.source_event_ids, *p2.source_event_ids})
                relationships.append(
                    IntelEntityRelationship(
                        case_id=case_id,
                        source_entity_id=p1.id,
                        target_entity_id=p2.id,
                        relationship_type="POSSIBLE_MATCH",
                        confidence_category=conf,
                        match_score=Decimal(str(round(score, 2))),
                        is_inferred=True,
                        review_status="PENDING_REVIEW",
                        explanation=f"RapidFuzz Tamil/English/initial similarity score {score:.1f}% between '{p1.display_name}' and '{p2.display_name}'.",
                        limitations="Name/initial similarity is a candidate lead only; requires IO verification and never auto-merges identities.",
                        source_event_ids=source_event_ids,
                        source_evidence_ids=sorted({
                            evidence_by_event_id[event_id]
                            for event_id in source_event_ids
                            if event_id in evidence_by_event_id
                        }),
                    )
                )

    db.add_all(identifier_rows)
    db.add_all(relationships)
    db.flush()
    restore_relationship_reviews(db, case_id, relationships)
    db.flush()

    return {
        "entities_created": len(entities_by_key),
        "relationships_created": len(relationships),
        "identity_windows": sum(len(v) for v in windows_by_number.values()),
        "reissued_number_conflicts": reissue_conflicts,
        "candidate_name_links": candidate_name_links,
    }
