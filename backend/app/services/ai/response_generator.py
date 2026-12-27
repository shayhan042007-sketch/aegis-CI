"""Evidence-grounded response generator with APCI semantic-ceiling & robustness verification."""

from dataclasses import dataclass, field

from app.services.ai.provider import get_llm_provider
from app.services.ai.query_understanding import ParsedQuery
from app.services.ai.tool_router import ToolBundle
from app.services.apci.semantic_ceiling import evaluate_semantic_ceiling


@dataclass
class GroundedFinding:
    finding_type: str  # VERIFIED OBSERVATION | ANALYTICAL INFERENCE | UNCONFIRMED HYPOTHESIS | DATA GAP | BLOCKED CONCLUSION
    title: str
    summary: str
    robustness: str | None = None
    assumptions: list[str] = field(default_factory=list)
    counter_evidence: list[str] = field(default_factory=list)
    limitations: str | None = None
    next_step: str | None = None
    evidence_refs: list[dict] = field(default_factory=list)
    claim_id: str | None = None


@dataclass
class AssistantResponsePackage:
    answer_text: str
    findings: list[dict]
    evidence_refs: list[dict]
    claim_refs: list[dict]
    provider_used: str


def _claim_to_finding_type(claim) -> str:
    if claim.robustness == "BLOCKED":
        return "BLOCKED CONCLUSION"
    if claim.claim_type == "HYPOTHESIS":
        return "UNCONFIRMED HYPOTHESIS"
    if claim.claim_type == "INFERENCE":
        return "ANALYTICAL INFERENCE"
    return "VERIFIED OBSERVATION"


def _claim_to_grounded_finding(claim, bundle: ToolBundle) -> GroundedFinding:
    ceiling_check = evaluate_semantic_ceiling(claim.claim_category, claim.claim_statement)
    safe_statement = (
        ceiling_check.corrected_statement if ceiling_check.violated else claim.claim_statement
    )
    if claim.robustness == "BLOCKED":
        safe_statement = (
            f"[BLOCKED — Not an established conclusion] {safe_statement} "
            f"Reason: {claim.robustness_explanation}"
        )
    elif claim.robustness == "FRAGILE":
        safe_statement = f"[FRAGILE — {claim.robustness_explanation}] {safe_statement}"

    ev_refs = []
    for link in claim.evidence_links:
        ev = bundle.evidence_map.get(str(link.evidence_id))
        ev_refs.append(
            {
                "evidence_id": str(link.evidence_id),
                "evidence_number": ev.evidence_number if ev else "EVD",
                "sha256": link.evidence_sha256[:16] + "...",
                "row_number": link.source_row_number,
                "provenance": link.provenance_note,
            }
        )

    return GroundedFinding(
        finding_type=_claim_to_finding_type(claim),
        title=claim.title,
        summary=safe_statement,
        robustness=claim.robustness,
        assumptions=[f"{a.status}: {a.description}" for a in claim.assumptions],
        counter_evidence=[f"{ce.severity}: {ce.title}" for ce in claim.counter_evidence],
        limitations=claim.coverage_limitations or claim.semantic_ceiling_statement,
        next_step=(
            claim.assumptions[0].evidence_needed_to_resolve
            if claim.assumptions
            else None
        ),
        evidence_refs=ev_refs,
        claim_id=str(claim.id),
    )


def generate_grounded_response(
    parsed: ParsedQuery,
    bundle: ToolBundle,
) -> AssistantResponsePackage:
    """Convert deterministic tool outputs into APCI-verified findings and prose."""
    provider = get_llm_provider()

    if parsed.is_ambiguous and parsed.clarification_prompt:
        return AssistantResponsePackage(
            answer_text=parsed.clarification_prompt,
            findings=[],
            evidence_refs=[],
            claim_refs=[],
            provider_used=provider.provider_name,
        )

    findings: list[GroundedFinding] = []
    intents = {parsed.intent, *parsed.secondary_intents}

    # Check if case has no evidence/intelligence yet
    if not bundle.evidence_map:
        return AssistantResponsePackage(
            answer_text=(
                "No digital evidence records have been uploaded or processed for this case yet. "
                "Upload and process evidence (CDR, IPDR, CAF, Bank, UPI, Tower), then run the "
                "Investigation Intelligence Engine and APCI Claim Generator before querying."
            ),
            findings=[
                GroundedFinding(
                    finding_type="DATA GAP",
                    title="No evidence records available in case",
                    summary="No matching records exist because no evidence has been ingested.",
                    limitations="Absence of ingested evidence does not indicate absence of activity.",
                    next_step="Upload evidence in the Case Workspace.",
                )
            ],
            evidence_refs=[],
            claim_refs=[],
            provider_used=provider.provider_name,
        )

    # 1. APCI Claims (always prioritized for robustness/ceiling safety)
    if intents & {
        "CLAIM_REVIEW",
        "ASSUMPTION_REVIEW",
        "GENERAL_CASE_SUMMARY",
        "IP_ATTRIBUTION",
        "IDENTITY_HISTORY",
        "EVIDENCE_COVERAGE",
        "COUNTER_EVIDENCE",
    }:
        for claim in bundle.claims:
            if parsed.intent == "IP_ATTRIBUTION" and claim.claim_category != "CGNAT_ATTRIBUTION":
                continue
            if parsed.intent == "EVIDENCE_COVERAGE" and claim.claim_category != "COVERAGE_GAP":
                continue
            findings.append(_claim_to_grounded_finding(claim, bundle))

    # 2. Identity Lifecycle Ledger (reissued numbers & name variants)
    if "IDENTITY_HISTORY" in intents:
        reissued = [w for w in bundle.identity_windows if w.is_reissued_conflict]
        if reissued:
            nums = sorted({w.identifier_value for w in reissued})
            findings.append(
                GroundedFinding(
                    finding_type="VERIFIED OBSERVATION",
                    title=f"Reissued mobile number conflict detected ({', '.join(nums)})",
                    summary=(
                        f"Identity Lifecycle Ledger records {len(reissued)} validity windows across distinct "
                        f"subscribers for {', '.join(nums)}. Historical events cannot be merged with later owners."
                    ),
                    limitations="CAF identifies registered subscriber only, not physical handset holder.",
                    next_step="Check event timestamps against CAF activation/deactivation dates.",
                )
            )
        possible_matches = [
            r for r in bundle.relationships if r.relationship_type == "POSSIBLE_MATCH"
        ]
        if possible_matches:
            findings.append(
                GroundedFinding(
                    finding_type="UNCONFIRMED HYPOTHESIS",
                    title=f"{len(possible_matches)} candidate Tamil/English name variation match(es)",
                    summary=possible_matches[0].explanation,
                    limitations=possible_matches[0].limitations,
                    next_step="Verify via official KYC documents before confirming identity link.",
                )
            )

    # 3. CGNAT / Correlations
    if intents & {"CORRELATION_ANALYSIS", "IP_ATTRIBUTION"}:
        for c in bundle.correlations:
            if parsed.intent == "IP_ATTRIBUTION" and c.correlation_type != "SHARED_IP_CGNAT":
                continue
            f_type = (
                "BLOCKED CONCLUSION"
                if c.is_timezone_uncertain
                else ("ANALYTICAL INFERENCE" if c.attribution_grade != "GRADE_A_EXACT" else "VERIFIED OBSERVATION")
            )
            findings.append(
                GroundedFinding(
                    finding_type=f_type,
                    title=c.title,
                    summary=c.explanation,
                    limitations=c.limitations,
                )
            )

    # 4. Financial records & duplicates
    if "FINANCIAL_ANALYSIS" in intents:
        dup_ids = {d.event_id for d in bundle.duplicates}
        unique_fin = [e for e in bundle.financial_events if e.id not in dup_ids]
        findings.append(
            GroundedFinding(
                finding_type="VERIFIED OBSERVATION",
                title=f"Financial records summary ({len(unique_fin)} unique, {len(dup_ids)} duplicate(s) excluded)",
                summary=(
                    f"Found {len(unique_fin)} non-duplicate BANK/UPI record(s). "
                    f"{len(dup_ids)} duplicate import(s) were retained for auditability and excluded from independent totals."
                ),
                limitations="Transaction narration alone does not establish criminal intent or account ownership.",
            )
        )
        for p in bundle.patterns:
            if p.pattern_type in {"NODAL_ESCROW_REVIEW", "BALANCE_PROPORTIONALITY_NOTICE"}:
                findings.append(
                    GroundedFinding(
                        finding_type="UNCONFIRMED HYPOTHESIS",
                        title=p.title,
                        summary=p.explanation,
                        counter_evidence=[p.alternative_explanations] if p.alternative_explanations else [],
                        limitations=p.limitations,
                    )
                )

    # 5. Evidence coverage gaps
    if intents & {"EVIDENCE_COVERAGE", "GENERAL_CASE_SUMMARY"}:
        for m in bundle.coverage_manifests:
            if m.detected_gaps:
                findings.append(
                    GroundedFinding(
                        finding_type="DATA GAP",
                        title=f"Coverage gap detected ({len(m.detected_gaps)} multi-day interval(s))",
                        summary=f"Observed period {m.observed_start} to {m.observed_end} contains missing intervals.",
                        limitations=m.notes or "Missing records do NOT prove absence of communication.",
                        next_step="Request supplemental provider export for the missing interval.",
                    )
                )

    # 6. AUV Prioritisation & Guidance
    if intents & {"AUV_PRIORITISATION", "INVESTIGATION_GUIDANCE"}:
        for auv in bundle.auv_items[:5]:
            findings.append(
                GroundedFinding(
                    finding_type="ANALYTICAL INFERENCE",
                    title=f"[AUV {auv.auv_score} • {auv.priority}] {auv.request_title}",
                    summary=auv.suggested_evidence_request,
                    limitations=auv.explanation,
                    next_step=auv.suggested_evidence_request,
                )
            )
        if not bundle.auv_items:
            for g in bundle.guidance[:5]:
                findings.append(
                    GroundedFinding(
                        finding_type="ANALYTICAL INFERENCE",
                        title=f"[{g.priority}] {g.title}",
                        summary=g.reason,
                        limitations=g.missing_or_uncertain,
                        next_step=g.suggested_action,
                    )
                )

    # 7. Graph exploration
    if "GRAPH_EXPLORATION" in intents and bundle.graph_summary:
        findings.append(
            GroundedFinding(
                finding_type="VERIFIED OBSERVATION",
                title=f"Evidence Graph: {bundle.graph_summary['node_count']} nodes, {bundle.graph_summary['edge_count']} edges",
                summary="Graph links preserve direct observations (solid) vs. inferred/candidate links (dashed).",
                limitations="Graph associations do not determine guilt or automatically merge identities.",
            )
        )

    if not findings:
        findings.append(
            GroundedFinding(
                finding_type="DATA GAP",
                title="No matching intelligence findings yet",
                summary=(
                    "No intelligence findings or APCI claims matched your query in this case. "
                    "Ensure evidence is processed and the Intelligence Engine / APCI Claim Generator have been run."
                ),
                limitations="No data is invented when records are unavailable.",
            )
        )

    # Deduplicate evidence_refs and claim_refs
    all_ev_refs: dict[str, dict] = {}
    all_claim_refs: dict[str, dict] = {}
    lines = [
        f"Deterministic APCI Analysis ({parsed.intent}) — {len(findings)} grounded finding(s):"
    ]
    for idx, f in enumerate(findings, start=1):
        lines.append(f"{idx}. [{f.finding_type}] {f.title}: {f.summary}")
        if f.limitations:
            lines.append(f"   Limitation: {f.limitations}")
        for er in f.evidence_refs:
            all_ev_refs[er["evidence_id"]] = er
        if f.claim_id:
            all_claim_refs[f.claim_id] = {
                "claim_id": f.claim_id,
                "title": f.title,
                "robustness": f.robustness,
            }

    answer_text = "\n".join(lines)
    if provider.is_available():
        formatted = provider.format_explanation(answer_text)
        if formatted:
            answer_text = formatted

    return AssistantResponsePackage(
        answer_text=answer_text,
        findings=[
            {
                "finding_type": f.finding_type,
                "title": f.title,
                "summary": f.summary,
                "robustness": f.robustness,
                "assumptions": f.assumptions,
                "counter_evidence": f.counter_evidence,
                "limitations": f.limitations,
                "next_step": f.next_step,
                "evidence_refs": f.evidence_refs,
                "claim_id": f.claim_id,
            }
            for f in findings
        ],
        evidence_refs=list(all_ev_refs.values()),
        claim_refs=list(all_claim_refs.values()),
        provider_used=provider.provider_name,
    )
