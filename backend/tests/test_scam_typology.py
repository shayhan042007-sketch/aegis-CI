import json
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

import app.api.v1.police_intelligence as police_intelligence
from app.schemas.intelligence import ScamTypologyReviewRequest, ScamTypologyResultsResponse
from app.services.intelligence.scam_typology import (
    MODEL_VERSION,
    TAXONOMY,
    TAXONOMY_VERSION,
    classify_scam_typologies,
)
from app.services.intelligence.scam_typology_reviews import (
    ScamTypologyReviewConflict,
    ScamTypologyReviewSubmission,
    append_scam_typology_review,
)

FIXTURE = Path(__file__).parent / "fixtures" / "scam_typology_synthetic_cases.json"


@pytest.fixture(scope="module")
def synthetic_cases():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]


def test_synthetic_typology_set_covers_all_classes_ambiguous_and_hybrid(synthetic_cases):
    seen_expected = set()
    for case in synthetic_cases:
        result = classify_scam_typologies({**case, "case_id": "synthetic-case"})
        assert result["model_version"] == MODEL_VERSION
        assert result["taxonomy_version"] == TAXONOMY_VERSION
        assert len(result["suggestions"]) == len(TAXONOMY)
        assert len(result["classification_fingerprint"]) == 64
        if case["expected_top"]:
            seen_expected.add(case["expected_top"])
            assert result["suggestions"][0]["typology_key"] == case["expected_top"], case["name"]
            assert result["suggestions"][0]["classification"] in {"POSSIBLE", "STRONG"}
        else:
            assert result["suggestions"][0]["score"] <= case["expected_max_score"]
            assert all(item["classification"] == "WEAK" for item in result["suggestions"])
    assert seen_expected == {item.key for item in TAXONOMY}


def test_indicators_carry_event_evidence_references_and_missing_context(synthetic_cases):
    case = synthetic_cases[0]
    result = classify_scam_typologies({**case, "case_id": "synthetic-case"})
    suggestion = result["suggestions"][0]
    assert suggestion["supporting_event_ids"]
    assert suggestion["supporting_evidence_ids"]
    assert any(ref["kind"] == "EVIDENCE" for ref in suggestion["source_refs"])
    assert suggestion["indicators"]
    investment = next(item for item in result["suggestions"] if item["typology_key"] == "INVESTMENT_TRADING_SCAM")
    assert investment["missing_indicators"]


def test_explicit_contradiction_is_reported_and_reduces_score():
    positive = classify_scam_typologies({"case_id": "x", "text": ["Investment offer with guaranteed return and trading deposits"]})
    negative = classify_scam_typologies({"case_id": "x", "text": ["Not an investment offer; no trading or return was promised"]})
    positive_suggestion = next(item for item in positive["suggestions"] if item["typology_key"] == "INVESTMENT_TRADING_SCAM")
    negative_suggestion = next(item for item in negative["suggestions"] if item["typology_key"] == "INVESTMENT_TRADING_SCAM")
    assert negative_suggestion["contradictory_indicators"]
    assert negative_suggestion["score"] < positive_suggestion["score"]


class _Result:
    def __init__(self, row):
        self.row = row

    def scalar_one_or_none(self):
        return self.row


class _ReviewDb:
    def __init__(self):
        self.rows = []
        self.added = []

    def execute(self, statement):
        params = statement.compile().params
        key = next((value for name, value in params.items() if "request_key" in name), None)
        prior = next((row for row in self.rows if row.request_key == key), None)
        return _Result(prior)

    def add(self, row):
        self.added.append(row)

    def flush(self):
        self.rows.extend(row for row in self.added if row not in self.rows)


def test_investigator_review_is_append_only_and_idempotent():
    case_id, user_id, request_key = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    identity = ScamTypologyReviewSubmission(
        case_id=case_id,
        classification_fingerprint="a" * 64,
        typology_key="UPI_PAYMENT_FRAUD",
        decision="supported_for_review",
        rationale="Payment evidence should be examined.",
        investigator_user_id=user_id,
        model_version=MODEL_VERSION,
        taxonomy_version=TAXONOMY_VERSION,
        classification_score=78.5,
        source_event_ids=("event-1",),
        source_evidence_ids=("evidence-1",),
        request_key=request_key,
    )
    db = _ReviewDb()
    row, replayed = append_scam_typology_review(db, identity=identity)
    assert replayed is False
    assert len(db.rows) == 1
    assert row.case_id == case_id
    assert row.source_evidence_ids == ["evidence-1"]
    replay, was_replayed = append_scam_typology_review(db, identity=identity)
    assert replay is row and was_replayed is True
    assert len(db.rows) == 1
    changed = ScamTypologyReviewSubmission(**{**identity.__dict__, "decision": "not_supported"})
    with pytest.raises(ScamTypologyReviewConflict):
        append_scam_typology_review(db, identity=changed)


def test_typology_api_is_separate_case_scoped_and_rejects_unauthorized(monkeypatch):
    routes = [(route.path, route.methods) for route in police_intelligence.router.routes]
    assert ("/police/cases/{case_id}/intelligence/scam-typologies", {"GET"}) in routes
    assert ("/police/cases/{case_id}/intelligence/scam-typology-reviews", {"GET"}) in routes
    assert ("/police/cases/{case_id}/intelligence/scam-typology-reviews", {"POST"}) in routes
    db = SimpleNamespace(queried=False)

    def reject(*_args):
        raise HTTPException(status_code=403, detail="case not assigned")

    monkeypatch.setattr(police_intelligence, "verify_io_case_access", reject)
    monkeypatch.setattr(police_intelligence, "build_case_typology_context", lambda *_args: setattr(db, "queried", True))
    with pytest.raises(HTTPException) as error:
        police_intelligence.list_scam_typologies(uuid.uuid4(), top_k=8, current_user=object(), db=db)
    assert error.value.status_code == 403
    assert db.queried is False


def test_authorized_typology_endpoint_returns_versioned_case_snapshot(monkeypatch, synthetic_cases):
    case_id = uuid.uuid4()
    context = {**synthetic_cases[0], "case_id": str(case_id), "context_fingerprint": "f" * 64}
    verified = []
    monkeypatch.setattr(police_intelligence, "verify_io_case_access", lambda db, requested, user: verified.append(requested))
    monkeypatch.setattr(police_intelligence, "build_case_typology_context", lambda _db, requested: {**context, "case_id": str(requested)})
    result = police_intelligence.list_scam_typologies(
        case_id, top_k=8, current_user=SimpleNamespace(id=uuid.uuid4()), db=object()
    )
    parsed = ScamTypologyResultsResponse.model_validate(result)
    assert parsed.case_id == case_id
    assert parsed.model_version == MODEL_VERSION
    assert parsed.taxonomy_version == TAXONOMY_VERSION
    assert parsed.suggestions[0].typology_key == "UPI_PAYMENT_FRAUD"
    assert verified == [case_id]


def test_scam_typology_migration_has_append_only_protection():
    migration = (Path(__file__).parents[1] / "alembic" / "versions" / "0014_scam_typology_review.py").read_text(encoding="utf-8")
    assert 'down_revision: Union[str, None] = "0013_lead_review_history"' in migration
    assert "BEFORE UPDATE OR DELETE" in migration
    assert "BEFORE TRUNCATE" in migration
    assert "Refusing to downgrade 0014" in migration
