# MO Fingerprint

MO Fingerprint is a case-scoped advisory view for prioritizing cross-case review. It builds normalized operational summaries from existing complaint, normalized event, graph pattern, relationship, correlation, and scam-typology context. It does not create case links or infer offender identity.

## Construction and comparison

`aegis-mo-fingerprint-v1` records coarse feature dimensions such as event volume bands, payment channel presence, endpoint/destination diversity bands, within-case repeated entity counts by entity type, graph pattern types, coarse event-stage sequences, broad activity span and time-of-day bands, location-record coverage, and M6 typology cues. Raw names, phone/account/device values, exact amounts, coordinates, and exact timestamps are excluded from the fingerprint and comparison response. Each feature retains event/evidence or graph-record references where available. A SHA-256 digest is calculated over the canonical sorted feature key/value set, prefixed by the fingerprint version.

`aegis-mo-similarity-v1` compares equal dimensions and applies a weighted score: stage 1.5, deception/typology 1.4, payment 1.2, contact and graph 1.0, timing 0.8, infrastructure 0.7, and geography 0.5. Ordinal activity bands receive partial credit when adjacent; stage sequences use normalized character similarity; missing features lower scope coverage and are reported separately rather than treated as contradictions. Results are deterministically sorted by descending score, case number, then case ID. Thresholds are advisory bands (strong >=72, possible >=48, otherwise weak), not probabilities.

The read-only endpoint is `GET /api/v1/police/cases/{case_id}/intelligence/mo-fingerprint-suggestions`. It requires IO authorization and compares only the requesting investigator's active assignments, with a cap of 50 other cases and `top_k` capped at 20. No database state is written. The UI's review marker is local to the page and does not persist or link cases.

## Evaluation and limitations

The deterministic fixture `backend/tests/fixtures/mo_fingerprint_synthetic_cases.json` includes a recurring staged-contact/payment pair, a distinct investment pattern, a deliberately repeated synthetic payment identifier with otherwise different behavior, and a sparse case. Focused tests check top-rank retrieval on that known pair, identifier independence, provenance, missingness, evolving sequences, and authorization. The single-pair fixture sanity check is not an estimate of real-world precision, recall, or attribution accuracy. No outcome labels or validated cross-case links are available. Coarse operational features can still produce false positives, and source data coverage can be incomplete or inaccurate. Similarity is not proof of a shared offender, identity, relationship, or guilt.

## Investigator workflow

Open a case's Intelligence page and choose **MO Fingerprint**. Inspect score, feature coverage/version, each shared indicator and its source references, differences, and dimensions unavailable in one case. Follow references to the original case records and provenance. Use the local review marker only as a viewing aid; record any substantive case action through existing authorized case processes after independent evidence review. Never treat a high similarity score as attribution.
