import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
import uuid

import pytest
from fastapi import HTTPException

import app.api.v1.police_intelligence as police_intelligence
from app.schemas.intelligence import MoSimilarCaseResponse
from app.services.intelligence.mo_fingerprint import (
    FINGERPRINT_VERSION,
    build_case_mo_fingerprint,
    compare_mo_fingerprints,
    extract_mo_fingerprint,
    find_similar_authorized_cases,
)

FIXTURE = Path(__file__).parent / "fixtures" / "mo_fingerprint_synthetic_cases.json"


@pytest.fixture(scope="module")
def synthetic_cases():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]


def _fingerprint(case, case_id):
    context = {
        **case,
        "case_id": case_id,
        "events": [
            {**event, "timestamp": datetime.fromisoformat(event["timestamp"]) if event["timestamp"] else None}
            for event in case["events"]
        ],
    }
    return {"case_id": case_id, **extract_mo_fingerprint(context)}


def test_synthetic_recurrence_ranks_a_similar_case_above_different_and_identifier_only_cases(synthetic_cases):
    fingerprints = [_fingerprint(case, f"case-{index}") for index, case in enumerate(synthetic_cases)]
    ranked = sorted(
        (compare_mo_fingerprints(fingerprints[0], candidate)["score"], index)
        for index, candidate in enumerate(fingerprints[1:], start=1)
    )
    ranked.reverse()
    assert ranked[0][1] == 1
    assert compare_mo_fingerprints(fingerprints[0], fingerprints[1])["score"] > compare_mo_fingerprints(fingerprints[0], fingerprints[2])["score"]
    assert compare_mo_fingerprints(fingerprints[0], fingerprints[1])["score"] > compare_mo_fingerprints(fingerprints[0], fingerprints[3])["score"]
    # One known recurring pair in this tiny synthetic set: Hit@1 = 1. This is a fixture sanity check, not a real-world accuracy estimate.
    assert 1 / 1 == 1


def test_fingerprint_is_versioned_identifier_independent_and_keeps_provenance(synthetic_cases):
    original = _fingerprint(synthetic_cases[0], "case-a")
    altered_case = json.loads(json.dumps(synthetic_cases[0]))
    altered_case["events"][0]["source"] = "A-DIFFERENT-RAW-PHONE"
    altered_case["events"][0]["target"] = "A-DIFFERENT-RAW-COUNTERPART"
    altered = _fingerprint(altered_case, "case-a")
    assert original["fingerprint_version"] == FINGERPRINT_VERSION
    assert original["fingerprint"] == altered["fingerprint"]
    serialized = json.dumps(original)
    assert "PHONE-A" not in serialized
    assert "SAME-TEST-VPA-AS-A" not in serialized
    assert any(feature["source_event_ids"] and feature["source_evidence_ids"] for feature in original["features"])
    comparison = compare_mo_fingerprints(original, _fingerprint(synthetic_cases[1], "case-b"))
    assert comparison["shared_indicators"]
    assert comparison["shared_indicators"][0]["source_refs"]
    assert comparison["shared_indicators"][0]["candidate_refs"]


def test_aggregated_account_and_device_reuse_is_featured_without_identifier_values():
    fingerprint = extract_mo_fingerprint({
        "events": [], "text": [],
        "entity_reuse": {"DEVICE": {"reused_entity_count": 2, "event_ids": ["event-1", "event-2"]}, "BANK_ACCOUNT": {"reused_entity_count": 1, "event_ids": ["event-3"]}},
    })
    serialized = json.dumps(fingerprint)
    assert "infrastructure.reuse.device" in serialized
    assert "infrastructure.reuse.bank_account" in serialized
    assert "event-1" in serialized
    assert "canonical_value" not in serialized


def test_incomplete_fingerprint_reports_missing_dimensions_separately(synthetic_cases):
    source_id, candidate_id = uuid.uuid4(), uuid.uuid4()
    source = _fingerprint(synthetic_cases[0], str(source_id))
    incomplete = _fingerprint(synthetic_cases[4], str(candidate_id))
    comparison = compare_mo_fingerprints(source, incomplete)
    assert incomplete["completeness"] == "LOW"
    assert comparison["not_comparable_missing_features"]
    assert comparison["scope_coverage"] < 1
    assert all("source_refs" in item and "candidate_refs" in item for item in comparison["not_comparable_missing_features"])
    validated = MoSimilarCaseResponse(
        case_id=candidate_id, case_number="SYNTH-E", fingerprint=incomplete["fingerprint"],
        fingerprint_version=incomplete["fingerprint_version"], completeness=incomplete["completeness"], **comparison,
    )
    assert validated.differences or validated.not_comparable_missing_features


def test_stage_similarity_reports_possible_evolution(synthetic_cases):
    source = _fingerprint(synthetic_cases[0], "case-a")
    changed = json.loads(json.dumps(synthetic_cases[1]))
    changed["events"].append({"record_type": "CAF", "event_id": "b-event-5", "evidence_id": "b-evidence-5", "timestamp": "2026-02-12T20:00:00", "timestamp_uncertain": False})
    candidate = _fingerprint(changed, "case-b")
    comparison = compare_mo_fingerprints(source, candidate)
    assert comparison["evolving_pattern_signal"] is True
    assert "does not establish a common offender" in comparison["evolving_pattern_explanation"]


def test_source_case_assignment_is_required_before_comparison():
    source_id, user_id = uuid.uuid4(), uuid.uuid4()

    class Result:
        def scalar_one_or_none(self):
            return None

    class Db:
        calls = 0

        def execute(self, statement):
            self.calls += 1
            return Result()

    db = Db()
    with pytest.raises(PermissionError):
        find_similar_authorized_cases(db, source_case_id=source_id, investigator_user_id=user_id)
    assert db.calls == 1


def test_case_search_uses_only_active_assignments_for_requesting_investigator(monkeypatch, synthetic_cases):
    from app.services.intelligence import mo_fingerprint

    source_id, candidate_id, user_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    candidate = SimpleNamespace(id=candidate_id, case_number="SYNTH-2")

    class Result:
        def __init__(self, row=None, rows=None):
            self.row, self.rows = row, rows

        def scalar_one_or_none(self):
            return self.row

        def scalars(self):
            return SimpleNamespace(all=lambda: self.rows)

    class Db:
        statements = []

        def execute(self, statement):
            self.statements.append(statement)
            return Result(row=uuid.uuid4()) if len(self.statements) == 1 else Result(rows=[candidate])

    contexts = {
        source_id: _fingerprint(synthetic_cases[0], str(source_id)),
        candidate_id: _fingerprint(synthetic_cases[1], str(candidate_id)),
    }
    monkeypatch.setattr(mo_fingerprint, "_load_case_mo_data", lambda _db, case_id: (
        SimpleNamespace(id=case_id, case_number="SYNTH-1" if case_id == source_id else candidate.case_number),
        {"case_id": str(case_id), "events": [], "text": []},
    ))
    monkeypatch.setattr(mo_fingerprint, "extract_mo_fingerprint", lambda context: contexts[uuid.UUID(context["case_id"])])
    db = Db()
    result = find_similar_authorized_cases(db, source_case_id=source_id, investigator_user_id=user_id)
    assert len(result["candidates"]) == 1
    compiled = db.statements[1].compile()
    where_text = str(compiled)
    assert "case_assignments.io_user_id" in where_text
    assert "case_assignments.is_active IS true" in where_text
    assert compiled.params


def test_api_rejects_unauthorized_case_before_search(monkeypatch):
    case_id = uuid.uuid4()
    user = SimpleNamespace(id=uuid.uuid4())
    db = object()
    monkeypatch.setattr(police_intelligence, "verify_io_case_access", lambda *_: (_ for _ in ()).throw(HTTPException(403, "forbidden")))
    monkeypatch.setattr(police_intelligence, "find_similar_authorized_cases", lambda **_: pytest.fail("search must not run"))
    with pytest.raises(HTTPException) as error:
        police_intelligence.get_mo_fingerprint_suggestions(case_id, 10, 20.0, user, db)
    assert error.value.status_code == 403


def test_api_passes_case_and_investigator_scope_and_validates_response(monkeypatch):
    case_id, user_id = uuid.uuid4(), uuid.uuid4()
    user = SimpleNamespace(id=user_id)
    expected = {
        "source_case_id": str(case_id), "source_case_number": "CASE-1", "source_fingerprint": "aegis-mo-fingerprint-v1:" + "a" * 64,
        "fingerprint_version": FINGERPRINT_VERSION, "similarity_version": "aegis-mo-similarity-v1", "source_completeness": "LOW",
        "source_feature_count": 1, "source_features": [], "authorized_case_count": 1, "candidate_set_truncated": False,
        "top_k": 5, "minimum_score": 20.0, "candidates": [], "message": "No other actively assigned case met the selected similarity threshold.",
    }
    monkeypatch.setattr(police_intelligence, "verify_io_case_access", lambda *_: None)
    calls = {}

    def search(db, **kwargs):
        calls.update(kwargs)
        return expected

    monkeypatch.setattr(police_intelligence, "find_similar_authorized_cases", search)
    result = police_intelligence.get_mo_fingerprint_suggestions(case_id, 5, 20.0, user, object())
    assert calls["source_case_id"] == case_id
    assert calls["investigator_user_id"] == user_id
    assert result.source_case_id == case_id


def test_builder_preserves_case_identity(monkeypatch):
    case_id = uuid.uuid4()
    case = SimpleNamespace(id=case_id, case_number="SYNTH-1")
    monkeypatch.setattr("app.services.intelligence.mo_fingerprint._load_case_mo_data", lambda *_: (case, {"events": [], "text": []}))

    class Db:
        pass

    result = build_case_mo_fingerprint(Db(), case_id)
    assert result["case_id"] == str(case_id)
    assert result["case_number"] == "SYNTH-1"
