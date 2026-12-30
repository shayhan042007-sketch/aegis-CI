import json
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

import app.api.v1.police_intelligence as police_intelligence
from app.schemas.intelligence import TamilNameTwinsResponse
from app.services.intelligence.tamil_name_matching import (
    MATCHER_VERSION,
    find_tamil_name_twins,
    normalize_name,
    score_name_pair,
    transliterate_tamil,
)


FIXTURE_PATH = Path(__file__).parent / "fixtures" / "tamil_name_twins_synthetic.json"


@pytest.fixture(scope="module")
def synthetic_examples():
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))["examples"]


def test_synthetic_tamil_transliteration_set_categories_and_explanations(synthetic_examples):
    for example in synthetic_examples:
        result = score_name_pair(example["left"], example["right"])
        assert result["category"] == example["expected_category"], example["case"]
        assert 0.0 <= result["score"] <= 100.0
        assert result["matching_reasons"]
        assert result["left_normalized"]
        assert result["right_normalized"]
        assert result["left_transliteration"]
        assert result["right_transliteration"]


def test_unicode_punctuation_whitespace_mixed_script_and_tamil_transliteration():
    assert normalize_name("  R.\u00a0  Karthik—Kumar  ") == "r karthik kumar"
    assert transliterate_tamil("அருண்குமார்") == "arunkumaar"
    assert score_name_pair("ரவி-Kumar", "Ravi Kumar")["score"] == 100.0


def test_score_is_deterministic_and_not_an_identity_decision():
    first = score_name_pair("கார்த்திகேயன்", "Karthikeyan")
    second = score_name_pair("கார்த்திகேயன்", "Karthikeyan")
    assert first == second
    assert first["category"] == "STRONG_CANDIDATE"


class _RowsResult:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class _ReadOnlyDb:
    def __init__(self, rows):
        self.rows = rows
        self.statement = None

    def execute(self, statement):
        self.statement = statement
        return _RowsResult(self.rows)

    def add(self, *_args, **_kwargs):
        raise AssertionError("Tamil name suggestions must not write database rows")

    def commit(self):
        raise AssertionError("Tamil name suggestions must not commit database changes")


def _name_row(case_id, name, evidence_id):
    entity = SimpleNamespace(
        id=uuid.uuid4(), case_id=case_id, entity_type="PERSON_CANDIDATE", display_name=name
    )
    identifier = SimpleNamespace(
        id=uuid.uuid4(),
        entity_id=entity.id,
        case_id=case_id,
        identifier_type="SUBSCRIBER_NAME",
        raw_value=name,
        source_event_id=uuid.uuid4(),
        source_evidence_id=evidence_id,
    )
    return entity, identifier


def test_case_scoped_candidates_keep_entity_ids_provenance_and_do_not_mutate():
    case_id = uuid.uuid4()
    evidence_a, evidence_b = uuid.uuid4(), uuid.uuid4()
    rows = [_name_row(case_id, "அருண்குமார்", evidence_a), _name_row(case_id, "Arun Kumar", evidence_b)]
    db = _ReadOnlyDb(rows)

    result = find_tamil_name_twins(db, case_id)
    parsed = TamilNameTwinsResponse.model_validate(result)

    assert parsed.matcher_version == MATCHER_VERSION
    assert parsed.candidate_count == 1
    candidate = parsed.candidates[0]
    assert candidate.label == "UNVERIFIED IDENTITY CANDIDATE"
    assert {candidate.source_entity_id, candidate.target_entity_id} == {row[0].id for row in rows}
    assert set(candidate.source_evidence_ids) == {str(evidence_a), str(evidence_b)}
    assert set(candidate.source_event_ids) == {str(row[1].source_event_id) for row in rows}
    sql = str(db.statement)
    assert "intel_entities.case_id" in sql
    assert "intel_entity_identifiers.case_id" in sql
    scoped_values = [value for value in db.statement.compile().params.values() if value == case_id]
    assert len(scoped_values) == 2


def test_tamil_name_endpoint_rejects_unauthorized_case_before_query(monkeypatch):
    case_id = uuid.uuid4()
    db = _ReadOnlyDb([])
    monkeypatch.setattr(
        police_intelligence,
        "verify_io_case_access",
        lambda *_args: (_ for _ in ()).throw(HTTPException(status_code=403, detail="not assigned")),
    )
    with pytest.raises(HTTPException) as error:
        police_intelligence.list_tamil_name_twins(case_id, current_user=object(), db=db)
    assert error.value.status_code == 403
    assert db.statement is None


def test_tamil_name_route_is_separate_read_only_case_scoped_get():
    routes = {route.path: route.methods for route in police_intelligence.router.routes}
    path = "/police/cases/{case_id}/intelligence/tamil-name-twins"
    assert routes[path] == {"GET"}
