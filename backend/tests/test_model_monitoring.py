import json

import pytest

from app.api.v1.admin import admin_intelligence_monitoring
from app.core.permissions import require_admin
from app.services.intelligence import model_monitoring as monitoring


def test_drift_threshold_and_explainable_feature_alert():
    within = monitoring.calculate_drift({"features": [{"name": "count", "baseline_proportions": [0.5, 0.5], "proportions": [0.5, 0.5]}]}, 0.2)
    changed = monitoring.calculate_drift({"features": [{"name": "count", "baseline_proportions": [0.9, 0.1], "proportions": [0.1, 0.9]}]}, 0.2)
    assert within["status"] == "within_threshold"
    assert changed["status"] == "drift_detected"
    assert changed["drifted_features"][0]["feature"] == "count"
    assert "not verified outcome performance degradation" in changed["interpretation"]


def test_drift_without_baseline_is_unavailable_not_an_alert():
    assert monitoring.calculate_drift({"features": []})["status"] == "baseline_unavailable"


def test_metrics_aggregate_inference_latency_counts_and_fusion(monkeypatch):
    name = "monitoring-test-model"
    monkeypatch.setattr(monitoring, "_STATS", monitoring.defaultdict(lambda: {
        "successes": 0, "failures": 0, "unavailable_events": 0,
        "latencies_ms": monitoring.deque(maxlen=500), "candidate_counts": monitoring.deque(maxlen=500),
        "agreement": 0, "disagreement": 0, "single_model": 0, "drift": None,
    }))
    monitoring.record_inference(name, success=True, latency_ms=10, candidate_count=4)
    monitoring.record_inference(name, success=False, latency_ms=30, unavailable=True)
    stats = monitoring._STATS[name]
    assert stats["successes"] == 1 and stats["failures"] == 1
    assert stats["unavailable_events"] == 1
    assert list(stats["latencies_ms"]) == [10.0, 30.0]
    assert list(stats["candidate_counts"]) == [4]


def test_disposition_aggregation_is_aggregate_only():
    class Result:
        def all(self):
            return [("useful", 2), ("investigating", 1)]
    class Db:
        def execute(self, statement):
            return Result()
    result = monitoring.aggregate_dispositions(Db())
    assert result["count"] == 3
    assert result["counts"] == {"useful": 2, "investigating": 1, "not_actionable": 0, "deferred": 0}
    assert result["proportions"]["useful"] == pytest.approx(2 / 3)
    assert "not ground-truth" in result["interpretation"]
    assert "case" not in result


def test_registry_detects_missing_and_corrupt_artifact_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(monitoring.settings, "FLOW_SAGE_ARTIFACT_DIR", str(tmp_path / "missing"))
    assert monitoring.registry_status()[0]["status"] == "missing"
    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "flow_sage_metadata.json").write_text("{broken")
    monkeypatch.setattr(monitoring.settings, "FLOW_SAGE_ARTIFACT_DIR", str(bad))
    assert monitoring.registry_status()[0]["status"] == "corrupt"


def test_admin_monitoring_endpoint_requires_admin_and_is_read_only():
    route = next(route for route in __import__("app.api.v1.admin", fromlist=["router"]).router.routes
                 if getattr(route, "path", "") == "/admin/intelligence-monitoring")
    assert any(dependency.call is require_admin for dependency in route.dependant.dependencies)
    class Db:
        def execute(self, statement):
            class Rows:
                def all(self): return []
            return Rows()
        def add(self, *args): raise AssertionError("monitoring must not write")
        def commit(self): raise AssertionError("monitoring must not write")
    response = admin_intelligence_monitoring(current_user=object(), db=Db())
    assert {model["name"] for model in response["registry"]} == {"flowsage", "lead_ranker", "unified"}
    assert set(response["inference"]) == {"flowsage", "lead_ranker", "unified"}
