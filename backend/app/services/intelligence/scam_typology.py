"""Explainable hybrid scam typology routing over existing case context.

Weighted deterministic indicators combine complaint text/category and observed
event, graph-relationship, pattern and correlation summaries. Scores prioritize
review; they are not probabilities, accusations, or findings of guilt.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from dataclasses import dataclass
from typing import Any

MODEL_VERSION = "aegis-scam-typology-rules-v1"
TAXONOMY_VERSION = "aegis-india-scam-taxonomy-v1"
MAX_TOP_K = 8


@dataclass(frozen=True)
class PhraseSignal:
    key: str
    label: str
    phrases: tuple[str, ...]
    points: float


@dataclass(frozen=True)
class TypologyDefinition:
    key: str
    label: str
    description: str
    phrase_signals: tuple[PhraseSignal, ...]
    event_signals: tuple[tuple[str, str, float], ...]
    pattern_signals: tuple[tuple[str, str, float], ...]
    correlation_signals: tuple[tuple[str, str, float], ...]
    relationship_signals: tuple[tuple[str, str, float], ...]
    hallmark_indicators: tuple[str, ...]
    negated_phrases: tuple[str, ...]


def _p(key: str, label: str, phrases: tuple[str, ...], points: float) -> PhraseSignal:
    return PhraseSignal(key, label, phrases, points)


TAXONOMY: tuple[TypologyDefinition, ...] = (
    TypologyDefinition(
        "UPI_PAYMENT_FRAUD", "UPI and payment fraud", "Unauthorized or manipulated digital payment activity.",
        (_p("payment_language", "Payment / UPI language", ("upi", "qr code", "collect request", "payment link", "unauthorized transfer", "debit transaction", "payment fraud", "otp payment"), 34),
         _p("credential_or_remote_access", "Credential or remote-access cue", ("otp", "screen sharing", "remote access", "anydesk", "quick support"), 18)),
        (("UPI", "UPI transaction record", 20), ("BANK", "Bank transaction record", 8)),
        (("COMMON_BENEFICIARY", "Multiple-source beneficiary pattern", 18), ("NODAL_ESCROW_REVIEW", "Nodal / escrow narration", 8)),
        (("CALL_NEAR_TXN", "Communication near a financial event", 8),),
        (("TRANSFERRED_TO", "Observed transfer relationship", 8),),
        ("Payment request or transfer instruction", "UPI / bank transaction record", "Recipient or beneficiary linkage"),
        ("upi", "payment", "transfer"),
    ),
    TypologyDefinition(
        "PHISHING_IMPERSONATION", "Phishing and impersonation", "Credential capture or a false claim to represent a trusted person or institution.",
        (_p("phishing_language", "Phishing / credential-capture language", ("phishing", "fake website", "login link", "credential", "password reset", "account blocked", "verify your account", "kyc update", "otp shared"), 34),
         _p("impersonation_language", "Authority or institution impersonation cue", ("impersonat", "posing as", "pretending to be", "bank officer", "customer care", "police officer", "cbi officer", "government official"), 38),
         _p("link_or_call", "Link or unsolicited contact cue", ("sms link", "whatsapp link", "unknown caller", "video call", "short url"), 12)),
        (("CDR", "Call-detail record context", 7), ("IPDR", "Internet-session record context", 10)),
        (("REPEATED_CONTACT", "Repeated contact pattern", 8),),
        (("CALL_NEAR_TXN", "Communication near a financial event", 8),),
        (("CALLED", "Observed call relationship", 5),),
        ("False authority or brand representation", "Credential / link request", "Communication or access evidence"),
        ("phishing", "impersonation", "credential", "link"),
    ),
    TypologyDefinition(
        "INVESTMENT_TRADING_SCAM", "Investment and trading scams", "False investment, trading, or return promises used to induce deposits.",
        (_p("investment_language", "Investment / trading language", ("investment", "trading", "stock tip", "crypto", "cryptocurrency", "forex", "portfolio", "mutual fund", "trading app"), 38),
         _p("return_promise", "Unusual return / profit promise", ("guaranteed return", "fixed profit", "daily profit", "double your money", "high return", "assured profit"), 30),
         _p("withdrawal_fee", "Withdrawal / unlock fee cue", ("withdrawal fee", "unlock fee", "tax to withdraw", "account frozen"), 18)),
        (("UPI", "UPI transaction record", 8), ("BANK", "Bank transaction record", 8)),
        (("COMMON_BENEFICIARY", "Multiple-source beneficiary pattern", 12),),
        (("CALL_NEAR_TXN", "Communication near a financial event", 5),),
        (("TRANSFERRED_TO", "Observed transfer relationship", 6),),
        ("Investment or trading offer", "Return claim", "Deposit or withdrawal-fee evidence"),
        ("investment", "trading", "return", "deposit"),
    ),
    TypologyDefinition(
        "JOB_TASK_SCAM", "Job and task scams", "Fake recruitment or task schemes that solicit fees, deposits, or repeated top-ups.",
        (_p("job_language", "Recruitment / task language", ("job offer", "part time job", "work from home", "task job", "online task", "rating task", "review task", "like and earn", "recruitment"), 36),
         _p("fee_or_topup", "Upfront fee / task top-up cue", ("registration fee", "security deposit", "recharge task", "top up", "task commission", "withdraw earnings", "training fee"), 30)),
        (("UPI", "UPI transaction record", 10), ("BANK", "Bank transaction record", 6)),
        (("COMMON_BENEFICIARY", "Multiple-source beneficiary pattern", 10),),
        (("CALL_NEAR_TXN", "Communication near a financial event", 5),),
        (("TRANSFERRED_TO", "Observed transfer relationship", 5),),
        ("Job / task offer", "Upfront fee or repeated top-up", "Payment request or transfer evidence"),
        ("job", "task", "fee", "top up"),
    ),
    TypologyDefinition(
        "DIGITAL_ARREST_SCAM", "Digital arrest scams", "Threats of remote arrest or fabricated legal process used to coerce a victim.",
        (_p("arrest_language", "Digital-arrest / fabricated legal-process language", ("digital arrest", "virtual custody", "video call arrest", "arrest warrant", "police case", "cbi notice", "ed notice", "court warrant", "parcel containing drugs", "money laundering case"), 48),
         _p("coercion", "Coercive secrecy / continuous-call cue", ("stay on the call", "do not tell anyone", "keep this confidential", "verification of funds", "safe account", "threatened arrest"), 22)),
        (("CDR", "Call-detail record context", 10), ("UPI", "UPI transaction record", 7), ("BANK", "Bank transaction record", 7)),
        (("REPEATED_CONTACT", "Repeated contact pattern", 8),),
        (("CALL_NEAR_TXN", "Communication near a financial event", 10),),
        (("CALLED", "Observed call relationship", 5), ("TRANSFERRED_TO", "Observed transfer relationship", 5)),
        ("Arrest / legal-authority threat", "Remote or sustained contact", "Demand to transfer or verify funds"),
        ("arrest", "police", "warrant", "cbi"),
    ),
    TypologyDefinition(
        "LOAN_APP_FRAUD", "Loan and financial-application fraud", "Fraudulent loan applications, advance-fee lending, or abusive loan-app activity.",
        (_p("loan_language", "Loan / lending language", ("loan app", "instant loan", "digital loan", "loan approval", "lending app", "loan disbursal"), 38),
         _p("advance_fee_or_abuse", "Advance-fee / application-abuse cue", ("processing fee", "advance fee", "contacts permission", "contact list", "recovery harassment", "blackmail contacts", "apk loan app"), 30)),
        (("UPI", "UPI transaction record", 8), ("BANK", "Bank transaction record", 8), ("IPDR", "Internet-session record", 5)),
        (("REPEATED_CONTACT", "Repeated contact pattern", 6),),
        (("CALL_NEAR_TXN", "Communication near a financial event", 5),),
        (("TRANSFERRED_TO", "Observed transfer relationship", 5),),
        ("Loan offer / application", "Advance fee or app permission concern", "Lending or payment record"),
        ("loan", "lending", "application", "fee"),
    ),
    TypologyDefinition(
        "ROMANCE_SOCIAL_ENGINEERING", "Romance and social-engineering scams", "Trust-building or emotional manipulation used to obtain money or access.",
        (_p("relationship_language", "Romance / relationship language", ("dating app", "online romance", "romantic relationship", "love interest", "matrimonial site", "new online friend"), 36),
         _p("emotional_pretext", "Emotional pretext / gift cue", ("medical emergency", "customs fee", "gift parcel", "airfare", "emergency surgery", "urgent help", "trust me"), 26),
         _p("money_request", "Money / access request", ("send money", "borrow money", "share otp", "gift card", "transfer funds"), 12)),
        (("UPI", "UPI transaction record", 6), ("BANK", "Bank transaction record", 6), ("CDR", "Call-detail record context", 5)),
        (("REPEATED_CONTACT", "Repeated contact pattern", 8),),
        (("CALL_NEAR_TXN", "Communication near a financial event", 5),),
        (("CALLED", "Observed call relationship", 5), ("TRANSFERRED_TO", "Observed transfer relationship", 4)),
        ("Online relationship / trust-building", "Emotional or emergency pretext", "Money or access request"),
        ("romance", "relationship", "dating", "money"),
    ),
    TypologyDefinition(
        "MULTI_STAGE_HYBRID", "Multi-stage and hybrid scams", "Evidence suggests two or more distinct scam mechanisms or a staged transition.",
        (_p("stage_language", "Explicit multi-stage / hand-off cue", ("next stage", "then transferred", "later asked", "after that", "referred me to", "another department", "second phase", "different caller"), 20),),
        (), (), (), (),
        ("At least two distinct component typologies", "Evidence for a transition or hand-off between stages"),
        ("single unrelated event",),
    ),
)

TAXONOMY_BY_KEY = {definition.key: definition for definition in TAXONOMY}


def _refs(event_ids=(), evidence_ids=(), other=()) -> list[dict[str, str]]:
    refs = [{"kind": "EVENT", "id": str(value)} for value in event_ids if value]
    refs.extend({"kind": "EVIDENCE", "id": str(value)} for value in evidence_ids if value)
    refs.extend({"kind": kind, "id": str(value)} for kind, value in other if value)
    seen: set[tuple[str, str]] = set()
    result = []
    for ref in refs:
        key = (ref["kind"], ref["id"])
        if key not in seen:
            seen.add(key)
            result.append(ref)
    return result


def _indicator(key: str, label: str, points: float, basis: str, refs: list[dict[str, str]]) -> dict[str, Any]:
    return {"key": key, "label": label, "points": points, "basis": basis, "source_refs": refs}


def _is_negated(text: str, phrase: str) -> bool:
    escaped = re.escape(phrase).replace(r"\ ", r"\s+")
    return re.search(rf"\b(?:no|not|never|denies|denied|without)\s+(?:[\w'-]+\s+){{0,3}}{escaped}\b", text, re.IGNORECASE) is not None


def _score_definition(definition: TypologyDefinition, context: dict[str, Any]) -> dict[str, Any]:
    indicators: list[dict[str, Any]] = []
    text = " ".join(str(value or "") for value in context.get("text", []))
    folded = text.casefold()
    events = context.get("events", [])
    patterns = context.get("patterns", [])
    correlations = context.get("correlations", [])
    relationships = context.get("relationships", [])

    for signal in definition.phrase_signals:
        phrase = next((phrase for phrase in signal.phrases if phrase in folded), None)
        if phrase:
            indicators.append(_indicator(signal.key, signal.label, signal.points, f"Complaint/category text contains phrase cue '{phrase}'.", _refs(other=(("COMPLAINT", context.get("complaint_id")),) if context.get("complaint_id") else ())))

    for record_type, label, points in definition.event_signals:
        matches = [event for event in events if event.get("record_type") == record_type]
        if matches:
            indicators.append(_indicator(
                f"event_{record_type.casefold()}", label, min(points + max(0, len(matches) - 1) * 2, points + 8),
                f"{len(matches)} normalized {record_type} event(s) are present; record type alone is contextual, not proof of this typology.",
                _refs((event.get("event_id") for event in matches), (event.get("evidence_id") for event in matches)),
            ))

    financial_events = [event for event in events if event.get("record_type") in {"UPI", "BANK"}]
    financial_destinations = {event.get("target") for event in financial_events if event.get("target")}
    if financial_events and any(record_type in {"UPI", "BANK"} for record_type, _, _ in definition.event_signals):
        amount_values = {event.get("amount") for event in financial_events if event.get("amount")}
        if len(financial_events) >= 3 or len(financial_destinations) >= 2 or len(amount_values) >= 2:
            indicators.append(_indicator(
                "transaction_pattern", "Multiple / varied financial-event pattern", 10.0,
                f"Observed {len(financial_events)} bank/UPI event(s), {len(financial_destinations)} destination(s), and {len(amount_values)} amount value(s). This is contextual only.",
                _refs((event.get("event_id") for event in financial_events), (event.get("evidence_id") for event in financial_events)),
            ))

    for source, rules in (("patterns", definition.pattern_signals), ("correlations", definition.correlation_signals), ("relationships", definition.relationship_signals)):
        available = context.get(source, [])
        for key, label, points in rules:
            matches = [row for row in available if row.get("type") == key]
            if matches:
                if source == "patterns":
                    refs = _refs((event for row in matches for event in row.get("event_ids", [])), (ev for row in matches for ev in row.get("evidence_ids", [])), (("INTEL_PATTERN", row.get("id")) for row in matches))
                elif source == "correlations":
                    refs = _refs((event for row in matches for event in row.get("event_ids", [])), (ev for row in matches for ev in row.get("evidence_ids", [])), (("CORRELATION", row.get("id")) for row in matches))
                else:
                    refs = _refs((event for row in matches for event in row.get("event_ids", [])), (ev for row in matches for ev in row.get("evidence_ids", [])), (("RELATIONSHIP", row.get("id")) for row in matches))
                indicators.append(_indicator(f"{source}_{key.casefold()}", label, min(points + max(0, len(matches) - 1) * 2, points + 8), f"{len(matches)} existing {source[:-1]} signal(s) of type {key}.", refs))

    contradictions = [f"Explicit negation near '{phrase}' cue." for phrase in definition.negated_phrases if _is_negated(folded, phrase)]
    penalty = min(35.0, 18.0 * len(contradictions))
    raw_score = min(100.0, sum(indicator["points"] for indicator in indicators))
    score = round(max(0.0, raw_score - penalty), 2)
    category = "STRONG" if score >= 65 else "POSSIBLE" if score >= 30 else "WEAK"
    present_text = " ".join(f"{indicator['key']} {indicator['label']}" for indicator in indicators).casefold()
    hallmark_tokens = {
        "payment": ("payment_language", "event_upi", "event_bank", "transfer"),
        "upi": ("event_upi", "payment_language"),
        "recipient": ("common_beneficiary", "transferred_to"),
        "false authority": ("impersonation_language", "arrest_language"),
        "credential": ("phishing_language", "credential_or_remote_access"),
        "communication": ("event_cdr", "event_ipdr", "call_near_txn", "repeated_contact"),
        "investment": ("investment_language",),
        "return": ("return_promise",),
        "deposit": ("event_upi", "event_bank", "withdrawal_fee"),
        "job": ("job_language",),
        "fee": ("fee_or_topup", "event_upi", "event_bank"),
        "top-up": ("fee_or_topup", "event_upi", "event_bank"),
        "arrest": ("arrest_language",),
        "remote": ("event_cdr", "event_ipdr", "coercion"),
        "loan": ("loan_language",),
        "advance": ("advance_fee_or_abuse",),
        "lending": ("loan_language",),
        "application": ("loan_language",),
        "online": ("relationship_language",),
        "emotional": ("emotional_pretext",),
        "money": ("money_request", "event_upi", "event_bank", "transferred_to"),
    }
    missing = []
    for item in definition.hallmark_indicators:
        token = item.casefold().split()[0]
        required = hallmark_tokens.get(token, (token,))
        if not any(key in present_text for key in required):
            missing.append(item)
    refs = _refs((ref["id"] for indicator in indicators for ref in indicator["source_refs"] if ref["kind"] == "EVENT"), (ref["id"] for indicator in indicators for ref in indicator["source_refs"] if ref["kind"] == "EVIDENCE"), ((ref["kind"], ref["id"]) for indicator in indicators for ref in indicator["source_refs"] if ref["kind"] not in {"EVENT", "EVIDENCE"}))
    return {
        "typology_key": definition.key,
        "label": definition.label,
        "description": definition.description,
        "score": score,
        "classification": category,
        "indicators": indicators,
        "missing_indicators": missing,
        "contradictory_indicators": contradictions,
        "supporting_event_ids": sorted({ref["id"] for ref in refs if ref["kind"] == "EVENT"}),
        "supporting_evidence_ids": sorted({ref["id"] for ref in refs if ref["kind"] == "EVIDENCE"}),
        "source_refs": refs,
        "explanation": "Observed indicators: " + ("; ".join(indicator["label"] for indicator in indicators) if indicators else "none matched") + (f" Explicitly contradictory wording: {', '.join(contradictions)}." if contradictions else "."),
    }


def classify_scam_typologies(context: dict[str, Any], *, top_k: int = MAX_TOP_K) -> dict[str, Any]:
    """Return deterministic multi-label typology rankings over supplied case context."""
    results = {definition.key: _score_definition(definition, context) for definition in TAXONOMY if definition.key != "MULTI_STAGE_HYBRID"}
    # A component must have material support; generic record-type/relationship
    # context alone should not manufacture a multi-stage result.
    component_matches = [item for item in results.values() if item["score"] >= 40]
    hybrid_def = TAXONOMY_BY_KEY["MULTI_STAGE_HYBRID"]
    hybrid = _score_definition(hybrid_def, context)
    if len(component_matches) >= 2:
        component_refs = _refs(
            (event for item in component_matches for event in item["supporting_event_ids"]),
            (evidence for item in component_matches for evidence in item["supporting_evidence_ids"]),
        )
        stage_signal = any(indicator["key"] == "stage_language" for indicator in hybrid["indicators"])
        hybrid_points = min(100.0, 24.0 + 22.0 * len(component_matches) + (15.0 if stage_signal else 0.0))
        hybrid["indicators"].append(_indicator("multiple_component_typologies", "Multiple component typologies have independent indicators", hybrid_points, f"{len(component_matches)} component typologies crossed the 40-point routing floor.", component_refs))
        hybrid["supporting_event_ids"] = sorted({ref["id"] for ref in component_refs if ref["kind"] == "EVENT"})
        hybrid["supporting_evidence_ids"] = sorted({ref["id"] for ref in component_refs if ref["kind"] == "EVIDENCE"})
        hybrid["source_refs"] = component_refs
        hybrid["score"] = round(hybrid_points, 2)
        hybrid["classification"] = "STRONG" if hybrid_points >= 65 else "POSSIBLE"
        hybrid["explanation"] = f"Multiple component typologies have indicators ({', '.join(item['label'] for item in component_matches)}). This is a possible multi-stage routing signal, not proof that the events are connected."
    results["MULTI_STAGE_HYBRID"] = hybrid
    ordered = sorted(results.values(), key=lambda item: (-item["score"], item["typology_key"]))
    canonical = {
        "case_id": str(context.get("case_id") or ""),
        "model_version": MODEL_VERSION,
        "taxonomy_version": TAXONOMY_VERSION,
        "context_fingerprint": context.get("context_fingerprint", ""),
        "rankings": [{"typology_key": item["typology_key"], "score": item["score"]} for item in ordered],
    }
    fingerprint = hashlib.sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return {
        "case_id": str(context.get("case_id") or ""),
        "available": True,
        "model_version": MODEL_VERSION,
        "taxonomy_version": TAXONOMY_VERSION,
        "classification_fingerprint": fingerprint,
        "top_k": min(max(int(top_k), 1), MAX_TOP_K),
        "typology_count": len(TAXONOMY),
        "suggestions": ordered[: min(max(int(top_k), 1), MAX_TOP_K)],
        "message": None if any(item["score"] > 0 for item in ordered) else "No typology-specific indicators were detected in the available case context.",
    }


def build_case_typology_context(db, case_id: uuid.UUID) -> dict[str, Any]:
    """Read existing case, complaint, normalized-event, graph and pattern context."""
    from sqlalchemy import select

    from app.models.case import InvestigationCase
    from app.models.complaint import Complaint
    from app.models.intelligence import IntelCorrelation, IntelEntityRelationship, IntelPattern
    from app.models.parsing import NormalizedEvent

    row = db.execute(
        select(InvestigationCase, Complaint)
        .join(Complaint, Complaint.id == InvestigationCase.origin_complaint_id)
        .where(InvestigationCase.id == case_id)
    ).one_or_none()
    if row is None:
        raise ValueError("Investigation case was not found.")
    case, complaint = row
    events = db.execute(select(NormalizedEvent).where(NormalizedEvent.case_id == case_id)).scalars().all()
    patterns = db.execute(select(IntelPattern).where(IntelPattern.case_id == case_id)).scalars().all()
    correlations = db.execute(select(IntelCorrelation).where(IntelCorrelation.case_id == case_id)).scalars().all()
    relationships = db.execute(select(IntelEntityRelationship).where(IntelEntityRelationship.case_id == case_id)).scalars().all()
    context = {
        "case_id": str(case_id),
        "case_category": case.category,
        "text": [case.category, complaint.category, complaint.incident_description],
        "complaint_id": str(complaint.id),
        "events": [
            {"event_id": str(event.id), "evidence_id": str(event.evidence_id), "record_type": event.record_type,
             "amount": str(event.amount_decimal) if event.amount_decimal is not None else None,
             "source": event.primary_identifier_norm, "target": event.secondary_identifier_norm,
             "payload": event.normalized_payload or {}}
            for event in events
        ],
        "patterns": [
            {"id": str(pattern.id), "type": pattern.pattern_type,
             "event_ids": pattern.triggering_event_ids or [], "evidence_ids": pattern.source_evidence_ids or []}
            for pattern in patterns
        ],
        "correlations": [
            {"id": str(correlation.id), "type": correlation.correlation_type,
             "event_ids": correlation.source_event_ids or [], "evidence_ids": correlation.source_evidence_ids or []}
            for correlation in correlations
        ],
        "relationships": [
            {"id": str(relationship.id), "type": relationship.relationship_type,
             "event_ids": relationship.source_event_ids or [], "evidence_ids": relationship.source_evidence_ids or []}
            for relationship in relationships
        ],
    }
    context["context_fingerprint"] = hashlib.sha256(
        json.dumps(
            {
                "case_category": context["case_category"],
                "complaint_id": context["complaint_id"],
                "text": context["text"],
                "events": [{"event_id": str(event.id), "fingerprint": event.fingerprint} for event in events],
                "patterns": [(item["id"], item["type"], item["event_ids"], item["evidence_ids"]) for item in context["patterns"]],
                "correlations": [(item["id"], item["type"], item["event_ids"], item["evidence_ids"]) for item in context["correlations"]],
                "relationships": [(item["id"], item["type"], item["event_ids"], item["evidence_ids"]) for item in context["relationships"]],
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    return context
