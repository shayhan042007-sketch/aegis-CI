"""Module C: Deterministic Interpretation Sweep Engine."""

from sqlalchemy.orm import Session

from app.models.apci import (
    ClaimAssumption,
    InterpretationScenario,
    InterpretationSweep,
    InvestigationClaim,
)

SWEEP_COMPUTATION_VERSION = "apci-sweep-1.0.0"

# Predefined deterministic scenario rules by assumption category
SCENARIO_DEFINITIONS: dict[str, list[dict]] = {
    "TIMEZONE_ALIGNMENT": [
        {
            "key": "UTC_VS_IST_FLIP",
            "description": "Re-evaluate event sequence assuming bank timestamp is UTC while telecom CDR is IST (+05:30).",
            "survives_if_supported": True,
            "fail_outcome": "Under UTC vs IST reinterpretation, call-before-transfer sequence reverses or becomes indeterminate.",
            "pass_outcome": "Explicit timezone offsets confirm sequence holds across UTC/IST conversion.",
        }
    ],
    "SUBSCRIBER_CONTINUITY": [
        {
            "key": "NUMBER_REASSIGNMENT",
            "description": "Test whether the mobile number was reassigned to a different subscriber prior to or during the event window.",
            "survives_if_supported": True,
            "fail_outcome": "Number reassignment across CAF windows invalidates attributing historical events to the current subscriber.",
            "pass_outcome": "Confirmed validity window covers the event timestamp.",
        }
    ],
    "CGNAT_PORT_ATTRIBUTION": [
        {
            "key": "SHARED_IP_DIFFERENT_USER",
            "description": "Test whether another subscriber behind the same CGNAT public IP generated the session.",
            "survives_if_supported": True,
            "fail_outcome": "Without source-port logs, up to N other CGNAT subscribers could have used the same public IP.",
            "pass_outcome": "Source-port/NAT log confirms single-subscriber session mapping.",
        }
    ],
    "COVERAGE_COMPLETENESS": [
        {
            "key": "ACTIVITY_IN_GAP",
            "description": "Test whether relevant calls or messages occurred inside the missing CDR coverage gap.",
            "survives_if_supported": True,
            "fail_outcome": "Missing multi-day interval could contain relevant communication; absence cannot be claimed.",
            "pass_outcome": "Complete coverage confirmed for the requested period.",
        }
    ],
    "NAME_IDENTITY_LINK": [
        {
            "key": "COINCIDENTAL_NAME_SIMILARITY",
            "description": "Test whether Tamil/English name or initial similarity represents two distinct individuals.",
            "survives_if_supported": True,
            "fail_outcome": "Candidate link collapses if KYC records show distinct fathers' names or DOBs.",
            "pass_outcome": "KYC documents confirm the two name variants refer to the same individual.",
        }
    ],
    "DUPLICATE_EXCLUSION": [
        {
            "key": "DUPLICATE_NOT_INDEPENDENT",
            "description": "Test whether apparent repeated transfer is a duplicate statement import rather than a second transfer.",
            "survives_if_supported": True,
            "fail_outcome": "Counting duplicate import as independent would overstate financial loss.",
            "pass_outcome": "Duplicate exclusion verified; totals reflect unique transactions only.",
        }
    ],
    "LEGITIMATE_INFRASTRUCTURE": [
        {
            "key": "COMMERCIAL_NODAL_OR_CROWD_TOWER",
            "description": "Test whether nodal/escrow narration or busy-market tower overlap reflects routine legitimate activity.",
            "survives_if_supported": True,
            "fail_outcome": "Legitimate merchant/crowd activity explains the observation without unlawful coordination.",
            "pass_outcome": "Independent corroboration separates target activity from background traffic.",
        }
    ],
}


def run_interpretation_sweep(
    db: Session,
    claim: InvestigationClaim,
    assumptions: list[ClaimAssumption],
) -> tuple[InterpretationSweep, bool]:
    """Deterministically test configured alternative scenarios for a claim's assumptions."""
    scenarios_data: list[dict] = []
    all_survive = True

    for assump in assumptions:
        defs = SCENARIO_DEFINITIONS.get(
            assump.category,
            [
                {
                    "key": "ASSUMPTION_FALSIFIED",
                    "description": f"Test impact if assumption '{assump.description}' is false.",
                    "survives_if_supported": True,
                    "fail_outcome": assump.impact_if_false,
                    "pass_outcome": "Assumption is supported by verified evidence.",
                }
            ],
        )
        for sdef in defs:
            survives = assump.status in {"SUPPORTED", "NOT_APPLICABLE"}
            if not survives:
                all_survive = False
            scenarios_data.append(
                {
                    "scenario_key": sdef["key"],
                    "scenario_description": sdef["description"],
                    "assumption_tested": assump.description,
                    "claim_survives": survives,
                    "outcome_summary": sdef["pass_outcome"] if survives else sdef["fail_outcome"],
                    "evidence_refs": [str(link.evidence_id) for link in claim.evidence_links],
                }
            )

    sweep = InterpretationSweep(
        claim_id=claim.id,
        claim_version=claim.current_version,
        tested_assumptions=[
            {"id": str(a.id), "category": a.category, "status": a.status} for a in assumptions
        ],
        resulting_robustness=claim.robustness,
        computation_version=SWEEP_COMPUTATION_VERSION,
        scope_note="Only configured plausible deterministic scenarios were evaluated; not an exhaustive enumeration.",
    )
    db.add(sweep)
    db.flush()

    for sd in scenarios_data:
        db.add(InterpretationScenario(sweep_id=sweep.id, **sd))
    db.flush()

    return sweep, all_survive
