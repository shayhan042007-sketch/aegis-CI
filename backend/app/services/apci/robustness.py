"""Module D: Deterministic Robustness Classifier (ROBUST | FRAGILE | BLOCKED)."""

from dataclasses import dataclass


@dataclass
class RobustnessResult:
    classification: str  # ROBUST | FRAGILE | BLOCKED
    explanation: str


def classify_robustness(
    *,
    has_verifiable_evidence: bool,
    semantic_ceiling_violated: bool,
    has_critical_contradiction: bool,
    has_missing_critical_data: bool,
    assumptions: list,
    sweep_all_survive: bool,
) -> RobustnessResult:
    """Classify claim robustness strictly into ROBUST, FRAGILE, or BLOCKED."""
    if not has_verifiable_evidence:
        return RobustnessResult(
            classification="BLOCKED",
            explanation="BLOCKED: Supporting evidence is missing or its SHA-256 hash could not be verified.",
        )

    if semantic_ceiling_violated:
        return RobustnessResult(
            classification="BLOCKED",
            explanation="BLOCKED: Proposed statement exceeds the Semantic Ceiling permitted by the evidence.",
        )

    if has_missing_critical_data:
        return RobustnessResult(
            classification="BLOCKED",
            explanation="BLOCKED: Critical data quality or coverage limitations (e.g., missing interval or unverified OCR) prevent the conclusion.",
        )

    if has_critical_contradiction:
        return RobustnessResult(
            classification="BLOCKED",
            explanation="BLOCKED: An unresolved critical contradiction (e.g., conflicting validity window or rejected critical assumption) invalidates the claim.",
        )

    rejected_critical = [a for a in assumptions if a.status == "REJECTED" and a.is_critical]
    if rejected_critical:
        return RobustnessResult(
            classification="BLOCKED",
            explanation=f"BLOCKED: {len(rejected_critical)} critical assumption(s) were rejected.",
        )

    unresolved_material = [a for a in assumptions if a.status == "UNRESOLVED" and a.is_critical]
    if unresolved_material or not sweep_all_survive:
        reasons = []
        if unresolved_material:
            reasons.append(f"{len(unresolved_material)} material assumption(s) remain UNRESOLVED")
        if not sweep_all_survive:
            reasons.append("at least one plausible alternative scenario in the Interpretation Sweep changes the outcome")
        return RobustnessResult(
            classification="FRAGILE",
            explanation="FRAGILE: Finding has supporting evidence, but " + " and ".join(reasons) + ".",
        )

    return RobustnessResult(
        classification="ROBUST",
        explanation=(
            "ROBUST: Supporting evidence is hash-verified, critical assumptions are supported, "
            "all configured Interpretation Sweep scenarios hold, and no critical contradiction exists."
        ),
    )
