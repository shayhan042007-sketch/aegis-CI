from datetime import datetime, timedelta, timezone
import uuid

import pytest
from fastapi import HTTPException

import app.api.v1.police_intelligence as police_intelligence
from app.services.intelligence.behaviour_shift import BehaviourEvent, analyze_behaviour
from app.services.intelligence.gap_predictor import predict_gaps


def _events(activity, *, missing_at=()):
    start = datetime(2026, 1, 1, 8, tzinfo=timezone.utc)
    return [BehaviourEvent(str(index), "evidence-1", None if index in missing_at else start + timedelta(days=index),
                           "subject:test", value, value) for index, value in enumerate(activity)]


def test_behaviour_shift_normal_history_is_quiet_and_small_baseline_is_suppressed():
    assert analyze_behaviour(_events(["A", "B", "A", "B", "A", "B"]))["suggestions"] == []
    assert analyze_behaviour(_events(["A", "B", "X"]))["suggestions"] == []


def test_behaviour_shift_surfaces_change_and_preserves_partial_timeline_provenance():
    result = analyze_behaviour(_events(["A", "B", "A", "B", "A", "B", "X", "X"], missing_at=(1,)))
    assert result["untimed_observations"] == 1
    suggestion = result["suggestions"][0]
    assert {item["kind"] for item in suggestion["indicators"]} >= {"NOVEL_ACTIVITY"}
    assert len(suggestion["source_event_ids"]) == 8
    assert suggestion["source_evidence_ids"] == ["evidence-1"]
    assert any("no usable timestamp" in note for note in suggestion["limitations"])


def test_gap_predictor_distinguishes_confirmed_and_potential_and_keeps_source_refs():
    result = predict_gaps(
        evidence=[{"id": "ev-1", "category": "FINANCIAL"}], manifests=[],
        events=[{"id": "event-1", "evidence_id": "ev-1", "timestamp": None}],
        relationships=[{"id": "rel-1", "review_status": "PENDING_REVIEW", "source_evidence_ids": ["ev-1"]}],
        claims=[{"id": "claim-1", "verified": False, "evidence_ids": ["ev-1"]}],
    )
    assert any(item["status"] == "POTENTIAL" for item in result["suggestions"])
    confirmed = [item for item in result["suggestions"] if item["status"] == "CONFIRMED"]
    assert {item["gap_type"] for item in confirmed} >= {"TIMELINE_SEGMENT_MISSING", "UNVERIFIED_RELATIONSHIP", "CLAIM_VERIFICATION"}
    assert all(item["source_evidence_ids"] == ["ev-1"] for item in confirmed if item["gap_type"] != "TIMELINE_SEGMENT_MISSING")


def test_gap_predictor_recognizes_existing_parser_manifest_gap_classification():
    result = predict_gaps(evidence=[{"id": "ev-1", "category": "FINANCIAL"}],
        manifests=[{"evidence_id": "ev-1", "coverage_classification": "EXPLICIT_GAPS_DETECTED", "detected_gaps": ["14 days"]}],
        events=[], relationships=[], claims=[])
    assert any(item["gap_type"] == "INCOMPLETE_SOURCE_COVERAGE" and item["status"] == "CONFIRMED" for item in result["suggestions"])


def test_gap_predictor_marks_single_sided_transaction_trail_as_potential():
    result = predict_gaps(evidence=[{"id": "ev-1", "category": "FINANCIAL"}], manifests=[],
        events=[{"id": "tx-1", "evidence_id": "ev-1", "record_type": "UPI", "primary_identifier": "payer", "secondary_identifier": None, "timestamp": None}],
        relationships=[], claims=[])
    gap = next(item for item in result["suggestions"] if item["gap_type"] == "INCOMPLETE_TRANSACTION_TRAIL")
    assert gap["status"] == "POTENTIAL"
    assert gap["source_event_ids"] == ["tx-1"]


def test_gap_predictor_ambiguous_long_interval_is_potential_not_confirmed():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    result = predict_gaps(evidence=[{"id": "ev-1", "category": "DIGITAL"}], manifests=[],
        events=[{"id": "a", "evidence_id": "ev-1", "timestamp": start},
                {"id": "b", "evidence_id": "ev-1", "timestamp": start + timedelta(days=20)}],
        relationships=[], claims=[])
    assert any(item["gap_type"] == "TIMELINE_SEGMENT_MISSING" and item["status"] == "POTENTIAL" for item in result["suggestions"])


@pytest.mark.parametrize("endpoint", [police_intelligence.get_case_behaviour_shift, police_intelligence.get_case_gap_predictions])
def test_advisory_api_rejects_unassigned_case_before_query(endpoint, monkeypatch):
    case_id = uuid.uuid4()
    monkeypatch.setattr(police_intelligence, "verify_io_case_access",
        lambda *args: (_ for _ in ()).throw(HTTPException(status_code=403, detail="not assigned")))
    class NoQueryDb:
        def execute(self, *args, **kwargs):
            raise AssertionError("unauthorized requests must not query case data")
    with pytest.raises(HTTPException) as error:
        endpoint(case_id=case_id, current_user=object(), db=NoQueryDb())
    assert error.value.status_code == 403


def test_advisory_routes_are_separate_get_endpoints():
    routes = {route.path: route.methods for route in police_intelligence.router.routes}
    assert routes["/police/cases/{case_id}/intelligence/behaviour-shift"] == {"GET"}
    assert routes["/police/cases/{case_id}/intelligence/gap-predictor"] == {"GET"}
