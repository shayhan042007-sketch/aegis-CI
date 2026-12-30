# Tamil Name Twin

Tamil Name Twin is a separate, read-only investigator advisory view at:

```text
GET /api/v1/police/cases/{case_id}/intelligence/tamil-name-twins?top_k=30&minimum_score=42
```

The route uses the existing IO authentication and case-assignment check. It reads only case-scoped `PERSON_CANDIDATE` identifiers whose type is `SUBSCRIBER_NAME`. It does not create or update entities, relationships, evidence, or review history. Existing entity IDs are returned with each pair.

## Matching and score interpretation

Names are NFKC-normalized, case-folded, stripped of punctuation as token boundaries, and whitespace-collapsed. Tamil text is transliterated using the versioned built-in Tamil character map. A transliteration comparison key folds common Latin spelling variants such as long vowels, `zh/l`, `th/t`, `sh/s`, and `v/w`. This is a practical comparison aid, not a linguistic standard.

The deterministic 0–100 review score is a weighted sum of:

- 35% normalized transliteration character similarity;
- 35% token-set similarity;
- 30% approximate phonetic-key similarity.

Categories are `STRONG_CANDIDATE` (85+), `POSSIBLE_CANDIDATE` (65–84.99), and `WEAK_CANDIDATE` (below 65). By default, pairs below 42 are omitted. These values are heuristics, not calibrated probabilities, confidence that two people are identical, or proof. The API bounds `top_k` at 50, examined source name rows at 600, and distinct entities at 250; truncation is reported.

Each result includes both original names, normalized forms, transliteration keys, component scores, matching-reason strings, unchanged entity IDs, and source event/evidence IDs. The UI links evidence references to the existing evidence record and chain-of-custody page. Its optional review marker is temporary page state, not a case-ledger decision.

## Synthetic evaluation fixtures

`backend/tests/fixtures/tamil_name_twins_synthetic.json` contains synthetic cross-script equivalents, mixed-script input, a difficult transliteration, and deliberately different names. Focused tests check expected category behavior, deterministic scores, Unicode/punctuation handling, case-scoped provenance, authorization, and the read-only API contract. This is a small regression fixture set, not a statistically representative evaluation and not evidence of real-world accuracy.

For a labeled evaluation with reviewed investigator outcomes, report a confusion matrix and per-category precision, recall, and F1, plus false-positive rate at each chosen threshold. Split by person/name family before tuning so spelling variants of one synthetic identity do not appear across evaluation partitions. Keep investigator dispositions separate from model-training labels unless a separately governed, verified outcome dataset exists.

## Limitations and investigator use

- Tamil romanization varies by region, language background, and record author. The built-in mapping cannot cover every spelling or dialect.
- Initials, reordered name components, honorifics, compound names, OCR errors, and code-switching can produce missed or spurious candidates.
- Similar or identical names can refer to different people. A high score does not establish identity; a low score does not rule identity out.
- The matching service is deterministic and rule-based. It does not learn from case data or infer relationships from names alone.
- Review suggestions in the Tamil Name Twins tab, inspect the cited source records and their chain of custody, and keep entities separate unless independently established under the existing investigator workflow. No suggestion is automatically merged or confirmed.
