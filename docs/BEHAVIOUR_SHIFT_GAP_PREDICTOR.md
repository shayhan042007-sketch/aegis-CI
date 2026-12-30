# Behaviour Shift and Gap Predictor

## Scope and integration

M3 and M4 are deterministic, rule-based advisory services exposed as separate case-authorized GET endpoints:

- `GET /api/v1/police/cases/{case_id}/intelligence/behaviour-shift`
- `GET /api/v1/police/cases/{case_id}/intelligence/gap-predictor`

Both call the active IO assignment guard before querying case-scoped records. They do not create analysis-run rows or write evidence, relationships, APCI claims, or case state. The investigator workspace presents both outputs together under **Behaviour Shift & Gap Predictor**. Source event/evidence IDs are carried through each applicable suggestion for investigator inspection.

## M3 temporal comparison

Normalized events are grouped by a one-way SHA-256-derived subject reference from the primary identifier; raw identifiers are not returned. Activity labels use normalized activity/event type with record type fallback, and sequence labels use normalized action with record type fallback. Events with no normalized timestamp are retained in counts and provenance but excluded from temporal comparisons.

The service sorts each subject's available timestamps and compares chronological halves when both contain at least three observations. It reports event-rate ratios, changes in most common UTC hour, recent activity categories absent from baseline, and recent adjacent sequence transitions absent from baseline. Indicators have explicit explanations, baseline/recent period bounds, severity, timestamps, and source references. No qualifying indicator means no suggestion. A short baseline can suppress a real change; incomplete records can create apparent changes or hide them.

## M4 gap analysis

The service checks available evidence categories, processing manifests and their coverage fields, normalized event timestamps, transaction identifier completeness, relationship review status, and whether the current APCI claim version has a passing verification record. Explicit manifest incompleteness, unverified relationships, untimed observations, and claims without a passing verification for the current version are reported as confirmed data conditions. One-sided transaction identifiers, missing source categories, absent coverage manifests, and long timeline intervals are potential gaps because source formats or unavailable records may account for them. Recommendations include priority, why the gap matters, and relevant record IDs.

## Synthetic evaluation

`backend/tests/fixtures/m3_m4_synthetic_cases.json` describes normal, unusual, incomplete-timeline, and ambiguous cases. Focused deterministic checks assert quiet behavior for a stable baseline and insufficient sample, detection of novel activity with preserved untimed-event provenance, confirmed versus potential coverage/transaction/claim/timeline cases, and rejection of unassigned cases before any case query. The focused run passed 9/9 synthetic and route/authorization cases; M3 stable and undersized baselines stayed quiet (2/2), M3 unusual/incomplete data was surfaced (1/1), M4 gap-classification cases matched expected statuses (4/4), and unauthorized access was rejected (2/2). See [`m3_m4_synthetic_evaluation.json`](m3_m4_synthetic_evaluation.json). These are implementation sanity checks, not precision/recall estimates or real-world accuracy claims.

## Limits

Observed event volume is not activity prevalence. A gap in these records does not establish that an event did or did not occur. Timing normalization assumptions and incomplete source collection can affect comparisons. A relationship awaiting review is not treated as false; it is surfaced as unverified. Investigators review all recommendations and make all investigative decisions.
