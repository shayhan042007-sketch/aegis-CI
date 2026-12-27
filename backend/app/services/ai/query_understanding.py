"""Deterministic Query Understanding, Entity Extraction & Intent Classification."""

import re
from dataclasses import dataclass, field

INTENT_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("AUV_PRIORITISATION", ("auv", "unlock value", "highest value", "request next", "improve the investigation", "what evidence should we request")),
    ("CLAIM_REVIEW", ("fragile", "blocked", "robust", "claim", "claims", "verif")),
    ("ASSUMPTION_REVIEW", ("assumption", "assumptions", "unresolved")),
    ("COUNTER_EVIDENCE", ("alternative explanation", "counter", "contradict", "limitation", "weak")),
    ("IP_ATTRIBUTION", ("ip ", "ipdr", "cgnat", "source port", "public ip")),
    ("IDENTITY_HISTORY", ("reissued", "reassigned", "identity", "subscriber", "caf", "validity", "name match", "ocr", "ported")),
    ("EVIDENCE_COVERAGE", ("missing", "gap", "coverage", "incomplete", "14-day", "fourteen")),
    ("FINANCIAL_ANALYSIS", ("bank", "transaction", "upi", "amount", "balance", "nodal", "escrow", "duplicate", "financial", "transfer")),
    ("CORRELATION_ANALYSIS", ("correlat", "timezone", "utc", "ist", "tower", "location", "before", "sequence")),
    ("PATTERN_ANALYSIS", ("pattern", "repeated", "frequency", "beneficiary", "proportionality")),
    ("INVESTIGATION_GUIDANCE", ("guidance", "next step", "recommend", "what should we do")),
    ("GRAPH_EXPLORATION", ("graph", "strongest connection", "connections", "network", "nodes", "edges")),
    ("ENTITY_LOOKUP", ("entity", "entities", "phone", "number", "account", "who")),
    ("GENERAL_CASE_SUMMARY", ("summary", "summarise", "summarize", "overview", "status")),
]


@dataclass
class ParsedQuery:
    intent: str
    secondary_intents: list[str] = field(default_factory=list)
    extracted_entities: dict[str, list[str]] = field(default_factory=dict)
    is_ambiguous: bool = False
    clarification_prompt: str | None = None


def extract_entities_from_query(text: str) -> dict[str, list[str]]:
    phones = re.findall(r"(?:\+?91[\s\-]?)?[6-9]\d{9}\b", text)
    ips = re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", text)
    upis = re.findall(r"\b[a-zA-Z0-9._-]+@[a-zA-Z0-9.-]+\b", text)
    dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", text)
    return {
        "phones": sorted(set(phones)),
        "ips": sorted(set(ips)),
        "upis": sorted(set(upis)),
        "dates": sorted(set(dates)),
    }


def classify_query(query: str) -> ParsedQuery:
    """Deterministically classify investigator question without LLM."""
    q_clean = query.strip()
    entities = extract_entities_from_query(q_clean)

    if len(q_clean) < 4 or q_clean.lower() in {"help", "hi", "hello", "?"}:
        return ParsedQuery(
            intent="UNKNOWN_QUERY",
            extracted_entities=entities,
            is_ambiguous=True,
            clarification_prompt=(
                "Your query is too brief. Please ask about entities, identity history, "
                "correlations, CGNAT IP attribution, financial transactions, coverage gaps, "
                "APCI claims (ROBUST/FRAGILE/BLOCKED), or AUV priorities."
            ),
        )

    q_lower = f" {q_clean.lower()} "
    matched: list[str] = []
    for intent, keywords in INTENT_RULES:
        if any(kw in q_lower for kw in keywords):
            matched.append(intent)

    # Multi-tool enrichment if specific phone/IP is mentioned
    if entities["phones"] and "IDENTITY_HISTORY" not in matched:
        matched.append("IDENTITY_HISTORY")
    if entities["ips"] and "IP_ATTRIBUTION" not in matched:
        matched.append("IP_ATTRIBUTION")

    if not matched:
        return ParsedQuery(
            intent="UNKNOWN_QUERY",
            extracted_entities=entities,
            is_ambiguous=True,
            clarification_prompt=(
                "I could not map that question to a specific investigation tool. "
                "Would you like a general case summary, a review of FRAGILE/BLOCKED claims, "
                "or missing-evidence AUV recommendations?"
            ),
        )

    return ParsedQuery(
        intent=matched[0],
        secondary_intents=matched[1:4],
        extracted_entities=entities,
        is_ambiguous=False,
    )
