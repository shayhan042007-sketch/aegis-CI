"""Versioned, identifier-independent modus-operandi fingerprints and similarity."""

from __future__ import annotations

import hashlib
import json
import uuid
from collections import Counter
from datetime import datetime
from typing import Any

from rapidfuzz import fuzz
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.case import CaseAssignment, InvestigationCase
from app.models.intelligence import IntelEntity
from app.models.parsing import NormalizedEvent
from app.services.intelligence.scam_typology import build_case_typology_context, classify_scam_typologies

FINGERPRINT_VERSION = "aegis-mo-fingerprint-v1"
SIMILARITY_VERSION = "aegis-mo-similarity-v1"
MAX_COMPARISON_CASES = 50
MAX_TOP_K = 20

_WEIGHTS = {
    "stages": 1.5,
    "deception": 1.4,
    "payment": 1.2,
    "contact": 1.0,
    "graph": 1.0,
    "timing": 0.8,
    "infrastructure": 0.7,
    "geography": 0.5,
}
_ORDINALS = {"none": 0, "single": 1, "low": 2, "moderate": 3, "high": 4, "very_high": 5}


def _count_band(count: int) -> str:
    if count <= 0:
        return "none"
    if count == 1:
        return "single"
    if count <= 3:
        return "low"
    if count <= 8:
        return "moderate"
    return "high"


def _period(hour: int) -> str:
    if 5 <= hour < 11:
        return "morning"
    if 11 <= hour < 17:
        return "day"
    if 17 <= hour < 22:
        return "evening"
    return "night"


def _refs(events=(), evidence=(), other=()) -> list[dict[str, str]]:
    refs = [{"kind": "EVENT", "id": str(item)} for item in events if item]
    refs.extend({"kind": "EVIDENCE", "id": str(item)} for item in evidence if item)
    refs.extend({"kind": kind, "id": str(item)} for kind, item in other if item)
    unique = {(ref["kind"], ref["id"]): ref for ref in refs}
    return [unique[key] for key in sorted(unique)]


def extract_mo_fingerprint(context: dict[str, Any]) -> dict[str, Any]:
    """Extract normalized operational features; raw identifiers never enter features/hash."""
    events = context.get("events", [])
    patterns = context.get("patterns", [])
    relationships = context.get("relationships", [])
    correlations = context.get("correlations", [])
    features: list[dict[str, Any]] = []

    def add(key: str, value: str, label: str, event_rows=(), extra_refs=()) -> None:
        event_rows = list(event_rows)
        features.append({
            "key": key,
            "value": value,
            "label": label,
            "weight": _WEIGHTS.get(key.split(".")[0], 1.0),
            "source_event_ids": sorted({str(row.get("event_id")) for row in event_rows if row.get("event_id")}),
            "source_evidence_ids": sorted({str(row.get("evidence_id")) for row in event_rows if row.get("evidence_id")}),
            "source_refs": _refs(
                (row.get("event_id") for row in event_rows),
                (row.get("evidence_id") for row in event_rows),
                extra_refs,
            ),
        })

    by_type: dict[str, list[dict[str, Any]]] = {}
    for event in events:
        by_type.setdefault(str(event.get("record_type") or "UNKNOWN"), []).append(event)

    calls = by_type.get("CDR", [])
    ipdrs = by_type.get("IPDR", [])
    payments = [*by_type.get("UPI", []), *by_type.get("BANK", [])]
    towers = by_type.get("TOWER", [])
    add("contact.volume", _count_band(len(calls)), "Observed call-detail activity volume", calls)
    contacts = {
        value
        for event in calls
        for value in (event.get("source"), event.get("target"))
        if value
    }
    if calls:
        add("contact.counterpart_diversity", _count_band(len(contacts)), "Distinct call-endpoint count band (values excluded)", calls)
    if ipdrs:
        add("infrastructure.internet_sessions", _count_band(len(ipdrs)), "Observed internet-session activity volume", ipdrs)
    if payments:
        add("payment.transaction_volume", _count_band(len(payments)), "Observed bank / UPI transaction volume", payments)
        for channel in sorted({str(event.get("record_type")) for event in payments}):
            channel_events = [event for event in payments if event.get("record_type") == channel]
            add(f"payment.channel.{channel.casefold()}", "present", f"Observed {channel} channel", channel_events)
        destinations = {event.get("target") for event in payments if event.get("target")}
        add("payment.destination_diversity", _count_band(len(destinations)), "Distinct payment-destination count band (values excluded)", payments)
        amounts = [event.get("amount") for event in payments if event.get("amount")]
        repeated_amount = len(amounts) - len(set(amounts))
        add("payment.amount_reuse", "repeated" if repeated_amount else "not_repeated", "Repeated amount pattern (exact amounts excluded)", payments)

    relationship_types = Counter(str(row.get("type")) for row in relationships if row.get("type"))
    for relation_type, count in sorted(relationship_types.items()):
        rows = [row for row in relationships if row.get("type") == relation_type]
        add(
            f"graph.relationship.{relation_type.casefold()}", _count_band(count),
            f"Existing graph relationship pattern: {relation_type}",
            [{"event_id": event} for row in rows for event in row.get("event_ids", [])],
            [*(("EVIDENCE", evidence) for row in rows for evidence in row.get("evidence_ids", [])), *(("RELATIONSHIP", row.get("id")) for row in rows)],
        )
    for pattern_type in sorted({str(row.get("type")) for row in patterns if row.get("type")}):
        rows = [row for row in patterns if row.get("type") == pattern_type]
        add(
            f"graph.pattern.{pattern_type.casefold()}", _count_band(len(rows)),
            f"Existing behavioral pattern summary: {pattern_type}",
            [{"event_id": event} for row in rows for event in row.get("event_ids", [])],
            [*(("EVIDENCE", evidence) for row in rows for evidence in row.get("evidence_ids", [])), *(("INTEL_PATTERN", row.get("id")) for row in rows)],
        )
    for correlation_type in sorted({str(row.get("type")) for row in correlations if row.get("type")}):
        rows = [row for row in correlations if row.get("type") == correlation_type]
        add(
            f"graph.correlation.{correlation_type.casefold()}", _count_band(len(rows)),
            f"Existing cross-record correlation pattern: {correlation_type}",
            [{"event_id": event} for row in rows for event in row.get("event_ids", [])],
            [*(("EVIDENCE", evidence) for row in rows for evidence in row.get("evidence_ids", [])), *(("CORRELATION", row.get("id")) for row in rows)],
        )

    entity_counts: Counter[str] = Counter(context.get("entity_types", []))
    for entity_type, count in sorted(entity_counts.items()):
        if entity_type in {"DEVICE", "IP_ADDRESS", "CELL_TOWER"}:
            add(f"infrastructure.entity_type.{entity_type.casefold()}", _count_band(count), f"Observed {entity_type} entity count band; values excluded")
    for entity_type, reuse in sorted(context.get("entity_reuse", {}).items()):
        reused_count = int(reuse.get("reused_entity_count", 0))
        if reused_count:
            add(
                f"infrastructure.reuse.{str(entity_type).casefold()}",
                _count_band(reused_count),
                f"Observed within-case {entity_type} reuse across multiple source events; identifier values excluded",
                [{"event_id": event_id} for event_id in reuse.get("event_ids", [])],
            )
    if towers or entity_counts.get("CELL_TOWER", 0):
        add("geography.location_observation", _count_band(len(towers) + entity_counts.get("CELL_TOWER", 0)), "Tower / location evidence coverage (locations excluded)", towers)

    timed_events = [event for event in events if event.get("timestamp") and not event.get("timestamp_uncertain")]
    event_types = {
        "CDR": "COMMUNICATION", "IPDR": "DIGITAL_ACCESS", "UPI": "PAYMENT", "BANK": "PAYMENT",
        "TOWER": "LOCATION", "CAF": "SUBSCRIBER_RECORD",
    }
    if timed_events:
        ordered = sorted(timed_events, key=lambda event: (event["timestamp"], str(event.get("event_id"))))
        stages: list[str] = []
        for event in ordered:
            stage = event_types.get(str(event.get("record_type")), "OTHER")
            if not stages or stages[-1] != stage:
                stages.append(stage)
        if len(stages) >= 2:
            add("stages.sequence", ">".join(stages[:8]), "Observed coarse event-stage sequence; timestamps and identities omitted", timed_events)
        times = [event["timestamp"] for event in timed_events]
        span_seconds = max(0.0, (max(times) - min(times)).total_seconds())
        span_band = "single_day" if span_seconds < 86400 else "one_to_seven_days" if span_seconds < 7 * 86400 else "over_seven_days"
        add("timing.case_activity_span", span_band, "Observed evidence activity-span band; exact times omitted", timed_events)
        if len(timed_events) >= 3:
            periods = Counter(_period(item["timestamp"].hour) for item in timed_events)
            peak_count = max(periods.values())
            peak_period = next(period for period, count in sorted(periods.items()) if count == peak_count)
            add("timing.peak_period", peak_period, "Most represented coarse UTC time-of-day band", timed_events)
    elif events:
        add("timing.coverage", "timestamps_unavailable_or_uncertain", "Usable event timestamps unavailable or marked uncertain", events)

    typology_result = classify_scam_typologies(context)
    for suggestion in typology_result["suggestions"]:
        if suggestion["score"] >= 30:
            add(
                f"deception.typology.{suggestion['typology_key'].casefold()}",
                suggestion["classification"].casefold(),
                f"Scam typology cue: {suggestion['label']} ({suggestion['classification']})",
                [{"event_id": event, "evidence_id": evidence} for event, evidence in zip(suggestion["supporting_event_ids"], suggestion["supporting_evidence_ids"])],
                ((ref["kind"], ref["id"]) for ref in suggestion["source_refs"] if ref["kind"] in {"COMPLAINT", "INTEL_PATTERN", "CORRELATION", "RELATIONSHIP"}),
            )

    features.sort(key=lambda item: (item["key"], item["value"]))
    fingerprint_source = [{"key": item["key"], "value": item["value"]} for item in features]
    canonical = json.dumps(fingerprint_source, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    fingerprint_digest = hashlib.sha256(f"{FINGERPRINT_VERSION}|{canonical}".encode("utf-8")).hexdigest()
    completeness = "HIGH" if len(features) >= 10 else "MEDIUM" if len(features) >= 5 else "LOW"
    return {
        "fingerprint_version": FINGERPRINT_VERSION,
        "fingerprint": f"{FINGERPRINT_VERSION}:{fingerprint_digest}",
        "fingerprint_digest": fingerprint_digest,
        "feature_count": len(features),
        "completeness": completeness,
        "features": features,
        "feature_keys": [item["key"] for item in features],
    }


def _load_case_mo_data(db: Session, case_id: uuid.UUID) -> tuple[InvestigationCase, dict[str, Any]]:
    from app.services.intelligence.scam_typology import build_case_typology_context

    case = db.execute(select(InvestigationCase).where(InvestigationCase.id == case_id)).scalar_one()
    context = build_case_typology_context(db, case_id)
    event_rows = db.execute(select(NormalizedEvent).where(NormalizedEvent.case_id == case_id)).scalars().all()
    summary_by_event = {summary["event_id"]: summary for summary in context["events"]}
    context["events"] = [
        {
            **summary_by_event[str(event.id)],
            "timestamp": event.normalized_timestamp_utc,
            "timestamp_uncertain": event.timestamp_uncertain,
        }
        for event in event_rows if str(event.id) in summary_by_event
    ]
    entities = db.execute(select(IntelEntity).where(IntelEntity.case_id == case_id)).scalars().all()
    context["entity_types"] = [entity.entity_type for entity in entities]
    reuse: dict[str, dict[str, Any]] = {}
    for entity in entities:
        if len(entity.source_event_ids or []) < 2:
            continue
        group = reuse.setdefault(entity.entity_type, {"reused_entity_count": 0, "event_ids": []})
        group["reused_entity_count"] += 1
        group["event_ids"].extend(str(event_id) for event_id in entity.source_event_ids)
    context["entity_reuse"] = reuse
    return case, context


def build_case_mo_fingerprint(db: Session, case_id: uuid.UUID) -> dict[str, Any]:
    case, context = _load_case_mo_data(db, case_id)
    result = extract_mo_fingerprint(context)
    return {
        "case_id": str(case.id),
        "case_number": case.case_number,
        **result,
    }


def _feature_similarity(key: str, left: str, right: str) -> float:
    if left == right:
        return 1.0
    if key in {"contact.volume", "contact.counterpart_diversity", "payment.transaction_volume", "payment.destination_diversity", "infrastructure.internet_sessions", "geography.location_observation"}:
        if left in _ORDINALS and right in _ORDINALS:
            return max(0.0, 1.0 - abs(_ORDINALS[left] - _ORDINALS[right]) * 0.25)
    if key == "stages.sequence":
        return fuzz.ratio(left, right) / 100.0
    if key == "timing.peak_period":
        adjacent = {"morning": "day", "day": "morning", "evening": "night", "night": "evening"}
        return 0.35 if adjacent.get(left) == right else 0.0
    return 0.0


def compare_mo_fingerprints(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    left_by_key = {feature["key"]: feature for feature in left["features"]}
    right_by_key = {feature["key"]: feature for feature in right["features"]}
    all_keys = sorted(set(left_by_key) | set(right_by_key))
    common_keys = sorted(set(left_by_key) & set(right_by_key))
    shared: list[dict[str, Any]] = []
    differences: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    weighted_sum = 0.0
    comparable_weight = 0.0
    shared_weight = 0.0
    union_weight = 0.0
    for key in all_keys:
        left_feature, right_feature = left_by_key.get(key), right_by_key.get(key)
        weight = max(left_feature.get("weight", 1.0) if left_feature else 0.0, right_feature.get("weight", 1.0) if right_feature else 0.0)
        union_weight += weight
        if left_feature is None or right_feature is None:
            present = left_feature or right_feature
            missing.append({
                "key": key,
                "available_in_case_id": left["case_id"] if left_feature else right["case_id"],
                "label": present["label"],
                "value": present["value"],
                "source_refs": left_feature["source_refs"] if left_feature else [],
                "candidate_refs": right_feature["source_refs"] if right_feature else [],
            })
            continue
        similarity = _feature_similarity(key, left_feature["value"], right_feature["value"])
        comparable_weight += weight
        weighted_sum += weight * similarity
        if similarity > 0:
            shared_weight += weight * similarity
            shared.append({
                "key": key,
                "label": left_feature["label"],
                "source_value": left_feature["value"],
                "candidate_value": right_feature["value"],
                "similarity": round(similarity, 3),
                "source_refs": left_feature["source_refs"],
                "candidate_refs": right_feature["source_refs"],
            })
        else:
            differences.append({
                "key": key,
                "label": left_feature["label"],
                "source_value": left_feature["value"],
                "candidate_value": right_feature["value"],
                "source_refs": left_feature["source_refs"],
                "candidate_refs": right_feature["source_refs"],
            })

    feature_match = weighted_sum / comparable_weight if comparable_weight else 0.0
    scope_coverage = len(common_keys) / len(all_keys) if all_keys else 0.0
    score = round(100.0 * (0.75 * feature_match + 0.25 * scope_coverage), 2)
    classification = "STRONG" if score >= 72 else "POSSIBLE" if score >= 48 else "WEAK"
    source_stage = left_by_key.get("stages.sequence", {}).get("value")
    candidate_stage = right_by_key.get("stages.sequence", {}).get("value")
    evolving = bool(source_stage and candidate_stage and source_stage != candidate_stage and fuzz.ratio(source_stage, candidate_stage) >= 50)
    return {
        "score": score,
        "classification": classification,
        "shared_feature_count": len(shared),
        "comparable_feature_count": len(common_keys),
        "feature_match": round(feature_match, 3),
        "scope_coverage": round(scope_coverage, 3),
        "shared_indicators": shared,
        "differences": differences,
        "not_comparable_missing_features": missing,
        "evolving_pattern_signal": evolving,
        "evolving_pattern_explanation": "Stage sequences partially overlap but differ; this may reflect incomplete evidence or a changed operating pattern. It does not establish a common offender." if evolving else None,
        "explanation": f"Compared {len(common_keys)} of {len(all_keys)} operational feature dimensions; shared operational similarity {feature_match:.0%}, feature-scope coverage {scope_coverage:.0%}. Missing dimensions are reported separately and are not treated as direct contradictions.",
    }


def find_similar_authorized_cases(
    db: Session,
    *,
    source_case_id: uuid.UUID,
    investigator_user_id: uuid.UUID,
    top_k: int = 10,
    minimum_score: float = 20.0,
) -> dict[str, Any]:
    top_k = min(max(int(top_k), 1), MAX_TOP_K)
    source_assignment = db.execute(
        select(CaseAssignment.id).where(
            CaseAssignment.case_id == source_case_id,
            CaseAssignment.io_user_id == investigator_user_id,
            CaseAssignment.is_active.is_(True),
        )
    ).scalar_one_or_none()
    if source_assignment is None:
        raise PermissionError("Source case is not in the investigator's active case assignment set.")
    cases = db.execute(
        select(InvestigationCase)
        .join(CaseAssignment, CaseAssignment.case_id == InvestigationCase.id)
        .where(
            CaseAssignment.io_user_id == investigator_user_id,
            CaseAssignment.is_active.is_(True),
            InvestigationCase.id != source_case_id,
        )
        .distinct()
        .order_by(InvestigationCase.case_number)
        .limit(MAX_COMPARISON_CASES + 1)
    ).scalars().all()
    truncated = len(cases) > MAX_COMPARISON_CASES
    cases = cases[:MAX_COMPARISON_CASES]
    source_case, source_context = _load_case_mo_data(db, source_case_id)
    source = {"case_id": str(source_case.id), **extract_mo_fingerprint(source_context)}
    candidates = []
    for candidate_case in cases:
        if candidate_case.id == source_case_id:
            continue
        _, candidate_context = _load_case_mo_data(db, candidate_case.id)
        candidate_fingerprint = extract_mo_fingerprint(candidate_context)
        comparison = compare_mo_fingerprints(source, {"case_id": str(candidate_case.id), **candidate_fingerprint})
        if comparison["score"] < minimum_score:
            continue
        candidates.append({
            "case_id": str(candidate_case.id),
            "case_number": candidate_case.case_number,
            "fingerprint": candidate_fingerprint["fingerprint"],
            "fingerprint_version": candidate_fingerprint["fingerprint_version"],
            "completeness": candidate_fingerprint["completeness"],
            **comparison,
        })
    candidates.sort(key=lambda item: (-item["score"], item["case_number"], item["case_id"]))
    return {
        "source_case_id": str(source_case.id),
        "source_case_number": source_case.case_number,
        "source_fingerprint": source["fingerprint"],
        "fingerprint_version": FINGERPRINT_VERSION,
        "similarity_version": SIMILARITY_VERSION,
        "source_completeness": source["completeness"],
        "source_feature_count": source["feature_count"],
        "source_features": source["features"],
        "authorized_case_count": len(cases) + 1,
        "candidate_set_truncated": truncated,
        "top_k": top_k,
        "minimum_score": minimum_score,
        "candidates": candidates[:top_k],
        "message": "No other actively assigned case met the selected similarity threshold." if not candidates else None,
    }
