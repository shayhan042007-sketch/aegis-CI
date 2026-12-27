"""Module E: Semantic Ceiling Evaluator — enforces maximum evidence-supported statements."""

import re
from dataclasses import dataclass

RULE_CONFIG_VERSION = "apci-ceiling-1.0.0"

DISALLOWED_OVERCLAIM_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\b(guilty|culprit|perpetrator|mastermind|criminal)\b", "Guilt or criminal determination is prohibited."),
    (r"\b(personally made|physically held|physically used|same individual|same person)\b", "Physical handset/account control cannot be inferred from subscriber/IP records alone."),
    (r"\b(caused|coordinated|conspired)\b", "Temporal correlation cannot establish causation or coordination."),
    (r"\b(exact location|gps position|physically stood)\b", "Cell tower overlap cannot prove exact physical location."),
    (r"\b(no communication occurred|proves absence|never contacted)\b", "Coverage gaps prevent concluding absence of activity."),
    (r"\b(entire balance is criminal|freeze entire|all funds are proceeds)\b", "Entire account balance cannot be attributed to a smaller linked credit."),
)

CEILING_BY_CATEGORY: dict[str, str] = {
    "IDENTITY_OWNERSHIP": "Subscriber record associates this identifier with the named subscriber during the documented validity window only; does not prove physical handset user.",
    "TEMPORAL_CORRELATION": "Events occurred within the configured time window under explicit timezone provenance; sequence/correlation is not causation.",
    "CGNAT_ATTRIBUTION": "Records share an observed public IP address; without source-port logs, single-subscriber attribution is not permitted.",
    "TOWER_OVERLAP": "Cell tower record indicates approximate sector coverage area, not exact GPS location of an individual.",
    "COVERAGE_GAP": "Records are missing for the documented interval; absence of records does not establish absence of communication.",
    "FINANCIAL_PROPORTIONALITY": "Linked transaction represents a specific amount; it does not establish that the entire account balance is tainted.",
    "NODAL_ESCROW": "Account narration contains nodal/escrow/gateway terminology requiring merchant verification; does not establish fraudulent purpose.",
    "DUPLICATE_TXN": "Repeated record matches an earlier import fingerprint and is excluded from independent transaction totals.",
    "CANDIDATE_NAME_MATCH": "Names share fuzzy/initial similarity as a candidate lead only; requires documentary verification before merging.",
}


@dataclass
class SemanticCeilingResult:
    violated: bool
    permitted_ceiling: str
    corrected_statement: str
    violation_reasons: list[str]


def evaluate_semantic_ceiling(
    claim_category: str,
    proposed_statement: str,
) -> SemanticCeilingResult:
    """Determine maximum permissible statement and flag overclaims."""
    ceiling = CEILING_BY_CATEGORY.get(
        claim_category,
        "Statement must remain strictly bounded by direct source observations and documented assumptions.",
    )
    violations: list[str] = []
    lower_stmt = proposed_statement.lower()

    for pattern, reason in DISALLOWED_OVERCLAIM_PATTERNS:
        if re.search(pattern, lower_stmt):
            violations.append(reason)

    if violations:
        corrected = f"{ceiling} [Corrected from overclaim]"
        return SemanticCeilingResult(
            violated=True,
            permitted_ceiling=ceiling,
            corrected_statement=corrected,
            violation_reasons=violations,
        )

    return SemanticCeilingResult(
        violated=False,
        permitted_ceiling=ceiling,
        corrected_statement=proposed_statement,
        violation_reasons=[],
    )
