"""Read-only evidence and investigation coverage gap suggestions (M4)."""
from __future__ import annotations

from typing import Iterable

MODEL_VERSION = "aegis-gap-predictor-rules-v1"


def predict_gaps(*, evidence: Iterable[dict], manifests: Iterable[dict], events: Iterable[dict],
                 relationships: Iterable[dict], claims: Iterable[dict]) -> dict:
    evidence, manifests, events = list(evidence), list(manifests), list(events)
    relationships, claims = list(relationships), list(claims)
    suggestions = []
    evidence_by_id = {str(item["id"]): item for item in evidence}
    manifest_by_evidence = {str(item["evidence_id"]): item for item in manifests}
    def add(kind, status, priority, title, why, evidence_ids=(), event_ids=(), entity_refs=(), details=None):
        suggestions.append({"gap_type": kind, "status": status, "priority": priority, "title": title,
            "why_it_matters": why, "source_evidence_ids": sorted(set(map(str, evidence_ids))),
            "source_event_ids": sorted(set(map(str, event_ids))), "entity_refs": sorted(set(map(str, entity_refs))),
            "details": details or {}})
    if not evidence:
        add("EVIDENCE_COVERAGE", "POTENTIAL", "HIGH", "No evidence is currently available",
            "The case view contains no evidence records, so source coverage cannot be assessed.")
    categories = {str(getattr(item.get("category"), "value", item.get("category", ""))) for item in evidence}
    for category, label in (("FINANCIAL", "financial records"), ("TELECOM", "telecom records"), ("DIGITAL", "digital communications or files")):
        if category not in categories:
            add("EVIDENCE_COVERAGE", "POTENTIAL", "MEDIUM", f"No {label} are recorded",
                "This source class may help corroborate relevant events; availability depends on the investigative scope.",
                details={"category": category})
    for evidence_id, item in evidence_by_id.items():
        manifest = manifest_by_evidence.get(evidence_id)
        if manifest is None:
            add("COVERAGE_MANIFEST_MISSING", "POTENTIAL", "MEDIUM", "Evidence coverage is not described",
                "Without a processed coverage manifest, the period and completeness of this source cannot be assessed.",
                evidence_ids=[evidence_id], details={"evidence_number": item.get("evidence_number")})
            continue
        coverage_class = str(manifest.get("coverage_classification") or "").upper()
        if any(marker in coverage_class for marker in ("PARTIAL", "INCOMPLETE", "GAP", "UNKNOWN")) or manifest.get("missing_required_fields") or manifest.get("detected_gaps"):
            add("INCOMPLETE_SOURCE_COVERAGE", "CONFIRMED", "HIGH", "Source coverage is marked incomplete",
                "The processing manifest records incomplete coverage or missing fields, which can leave activity unobserved.",
                evidence_ids=[evidence_id], details={"coverage_classification": manifest.get("coverage_classification"),
                    "missing_required_fields": manifest.get("missing_required_fields", []), "detected_gaps": manifest.get("detected_gaps", [])})
        start, end = manifest.get("observed_start"), manifest.get("observed_end")
        if start and end and start > end:
            add("INVALID_COVERAGE_INTERVAL", "CONFIRMED", "HIGH", "Observed coverage interval is inconsistent",
                "The manifest start follows its end, so the usable observation window needs review.", evidence_ids=[evidence_id])
    for rel in relationships:
        status = str(rel.get("review_status") or "PENDING_REVIEW")
        if status not in {"CONFIRMED_BY_IO", "CONFIRMED"}:
            add("UNVERIFIED_RELATIONSHIP", "CONFIRMED", "MEDIUM", "Relationship remains unverified",
                "This relationship is present as an intelligence suggestion but has not been confirmed by an investigator.",
                evidence_ids=rel.get("source_evidence_ids", []), event_ids=rel.get("source_event_ids", []),
                entity_refs=[rel.get("source_entity_id", ""), rel.get("target_entity_id", "")],
                details={"relationship_id": str(rel.get("id", "")), "review_status": status})
    untimed = [e for e in events if e.get("timestamp") is None]
    if untimed:
        add("TIMELINE_SEGMENT_MISSING", "CONFIRMED", "MEDIUM", "Some event timestamps are unavailable",
            "Events without normalized timestamps cannot be placed in sequence or used to establish temporal gaps.",
            evidence_ids=[e.get("evidence_id", "") for e in untimed], event_ids=[e.get("id", "") for e in untimed],
            details={"untimed_event_count": len(untimed)})
    one_sided_transactions = [e for e in events
        if str(e.get("record_type", "")).upper() in {"BANK", "UPI", "TRANSACTION"}
        and bool(e.get("primary_identifier")) != bool(e.get("secondary_identifier"))]
    if one_sided_transactions:
        add("INCOMPLETE_TRANSACTION_TRAIL", "POTENTIAL", "MEDIUM", "Transaction records have only one linked identifier",
            "A missing counterparty identifier can prevent the available records from showing both sides of a transaction; confirm whether the source format omits this field by design.",
            evidence_ids=[e.get("evidence_id", "") for e in one_sided_transactions],
            event_ids=[e.get("id", "") for e in one_sided_transactions],
            details={"one_sided_record_count": len(one_sided_transactions)})
    dated = sorted(e["timestamp"] for e in events if e.get("timestamp") is not None)
    if len(dated) >= 2:
        deltas = [(b - a).total_seconds() for a, b in zip(dated, dated[1:])]
        positive = [d for d in deltas if d > 0]
        if positive:
            typical = sorted(positive)[len(positive) // 2]
            for index, delta in enumerate(deltas):
                threshold = 7 * 86400 if len(positive) == 1 else max(typical * 10, 7 * 86400)
                if delta > threshold:
                    gap_events = events
                    add("TIMELINE_SEGMENT_MISSING", "POTENTIAL", "LOW", "Large interval between observed events",
                        "A long interval may reflect missing records or simply no recorded activity; confirm source coverage before drawing conclusions.",
                        event_ids=[e["id"] for e in gap_events if e.get("timestamp") in {dated[index], dated[index + 1]}],
                        details={"gap_seconds": delta, "from": dated[index].isoformat(), "to": dated[index + 1].isoformat()})
                    break
    for claim in claims:
        if not claim.get("verified", False):
            add("CLAIM_VERIFICATION", "CONFIRMED", "MEDIUM", "Claim has no passing verification record",
                "The claim is not marked as passing verification; review its evidence links and reproducibility before relying on it.",
                evidence_ids=claim.get("evidence_ids", []), event_ids=claim.get("event_ids", []),
                details={"claim_id": str(claim.get("id", "")), "robustness": claim.get("robustness")})
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    suggestions.sort(key=lambda item: (order[item["priority"]], item["gap_type"], item["title"], item["source_evidence_ids"]))
    return {"model_version": MODEL_VERSION, "evidence_count": len(evidence), "event_count": len(events),
        "suggestions": suggestions, "limitations": ["Potential gaps can be caused by unavailable sources or records outside this case.",
        "Recommendations are advisory and require investigator review."]}
