# Scam Typology Router

The case-scoped investigator view calls the read-only endpoint:

```text
GET /api/v1/police/cases/{case_id}/intelligence/scam-typologies?top_k=8
```

It uses the existing IO authentication and case-assignment authorization. Results combine the case and originating complaint category/description with normalized event types, existing entity relationship types, correlation summaries, and deterministic pattern-detection summaries. The API does not re-run or mutate those modules. It returns a versioned classification fingerprint, indicator-level point contributions, supporting evidence/event references, missing hallmarks, and explicitly negated cues.

## Taxonomy

The versioned taxonomy covers UPI/payment fraud, phishing/impersonation, investment/trading scams, job/task scams, digital-arrest scams, loan/financial-app fraud, romance/social-engineering scams, and multi-stage/hybrid scams. The router is multi-label: a case may have signals for several types.

## Method

This is a deterministic hybrid rules classifier, not a trained statistical model. Case narrative cues are combined with existing graph, pattern, event, and correlation context. Typology-specific signals have weighted point values. Multiple observed payment events/destinations can add context; existing fan-in, call-near-transaction, and transfer relationships add their own explainable indicators. Record type alone is explicitly treated as context, not proof.

Scores are capped at 100. `STRONG` starts at 65, `POSSIBLE` at 30, and `WEAK` is below 30. Explicit negated cue text lowers the score and is reported separately. The hybrid class requires at least two component types to independently reach the 40-point routing floor; generic transaction/call context alone cannot create a hybrid classification. These thresholds are heuristic routing choices, not probabilities or calibrated confidence.

## Investigator review

Investigators may append one of three assessments: `supported_for_review`, `not_supported`, or `needs_more_information`, with optional rationale. `POST /api/v1/police/cases/{case_id}/intelligence/scam-typology-reviews` requires an `Idempotency-Key`; the case-scoped GET returns the append-only history. Each event stores the classification fingerprint, typology/model/taxonomy versions, score, investigator, timestamp, and source event/evidence references. A changed case context requires refreshed suggestions. Review history does not update case status, evidence, entities, graph relationships, or APCI claims.

## Synthetic evaluation

`backend/tests/fixtures/scam_typology_synthetic_cases.json` contains eight designed examples with one expected top typology each, including a hybrid, plus an ambiguous call-only case that must stay weak. The focused fixture run matched all eight expected top classes; the ambiguous case remained below a score of 20. Tests also check provenance propagation, contradiction reporting, idempotent review, route authorization, and migration protection. This is deterministic fixture agreement only. It does not estimate precision, recall, or accuracy on real complaints.

For future reviewed datasets, report a confusion matrix and per-class precision, recall, and F1, plus macro-F1 and false-positive rates at the chosen thresholds. Split evaluation by case/scenario family before threshold tuning. Do not treat investigator assessments as verified fraud outcomes or guilt labels.

## Limitations

- Keyword and rule coverage can miss Tamil or other multilingual narratives, euphemisms, OCR errors, unseen scam variants, and indirect descriptions.
- One event can fit multiple typologies. Hybrid co-occurrence does not establish that events share an actor or form one campaign.
- Complaint descriptions and investigative records can be incomplete or inaccurate. Missing indicators are not evidence that an event did not occur.
- The fixed point weights and thresholds have not been calibrated on a representative, independently labeled real-world corpus.
- A `STRONG` result is a strong match to these rules only. It is not an accusation, proof of crime, identity, intent, or guilt. Investigators must inspect cited source records and make every classification decision.
