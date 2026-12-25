"""Regression tests for LabPilot scoped evidence and audit summary."""
import json
from datetime import datetime, timezone

import pytest

from super_ai.aiops import diagnostics as d


NOW = datetime(2026, 12, 25, 7, 30, tzinfo=timezone.utc)
ALERT = {
    "labels": {"service": "pytorch-training", "incident_id": "demo-train-current"},
    "startsAt": "2026-12-25T07:25:00Z",
}


@pytest.fixture
def service(monkeypatch):
    monkeypatch.setattr(d, "_now", lambda: NOW)
    instance = object.__new__(d.AiopsDiagnosticService)
    instance._cls_region = "ap-guangzhou"
    instance._cls_topic_id = "test-topic"
    return instance


def test_scoped_query(service):
    args = service._generic_search_log_step("Investigate", ALERT)["arguments"]
    assert args["Query"] == 'service:"pytorch-training" AND incident_id:"demo-train-current"'
    assert args["From"] == int(datetime(2026, 12, 25, 7, 20, tzinfo=timezone.utc).timestamp() * 1000)
    assert args["To"] == int(NOW.timestamp() * 1000)
    assert args["Limit"] == 20


def test_model_cannot_override_scope(service):
    args = service._normalized_search_log_step(
        {"arguments": {"Query": "*", "TopicId": "other", "Region": "other", "Limit": 1}},
        "Investigate", ALERT,
    )["arguments"]
    assert args == service._generic_search_log_step("Investigate", ALERT)["arguments"]


def test_manual_diagnostic_retains_original_behavior(service):
    args = service._generic_search_log_step("Investigate", {})["arguments"]
    assert args["Query"] == "*"
    assert args["To"] - args["From"] == 86400000


def test_invalid_scope_not_interpreted_as_query(service):
    with pytest.raises(ValueError, match="incident_id"):
        service._generic_search_log_step("Investigate", {"incident_id": 'x" OR *'})


def _output(*rows):
    return [{"text": json.dumps([{"LogJson": json.dumps(row)} for row in rows])}]


def test_scope_validates_exact_returned_fields():
    current = {"incident_id": "demo-train-current", "service": "pytorch-training"}
    old = {**current, "incident_id": "demo-train-old"}
    d._validate_scoped_search_log_output(_output(current), ALERT)
    d._validate_scoped_search_log_output(_output(), ALERT)
    with pytest.raises(ValueError, match="outside"):
        d._validate_scoped_search_log_output(_output(current, old), ALERT)
    with pytest.raises(ValueError, match="outside"):
        d._validate_scoped_search_log_output(_output({"service": "pytorch-training"}), ALERT)
    with pytest.raises(ValueError, match="outside"):
        d._validate_scoped_search_log_output(_output({**current, "service": "other"}), ALERT)
    with pytest.raises(ValueError, match="JSON"):
        d._validate_scoped_search_log_output([{"text": "invalid"}], ALERT)
    summary = json.loads(d._tool_result_summary("SearchLog", _output(current)))
    assert summary["records"][0]["incident_id"] == "demo-train-current"


def test_knowledge_summary_stays_valid_and_keeps_sources():
    payload = {"results": [
        {"source": "labpilot-cuda-oom-sop.md", "chunkId": str(i),
         "content": "模拟内容" * 3000, "metadata": {"private": "NOT_FOR_SUMMARY"}}
        for i in range(3)
    ]}
    summary = d._tool_result_summary("knowledge_retrieval", payload)
    parsed = json.loads(summary)
    assert len(summary) < 4000
    assert parsed["resultCount"] == len(parsed["results"]) == 3
    assert all(hit["source"] == "labpilot-cuda-oom-sop.md" for hit in parsed["results"])
    assert "NOT_FOR_SUMMARY" not in summary
    assert len(payload["results"][0]["content"]) == 12000


def test_knowledge_empty_results():
    assert json.loads(d._knowledge_result_summary({"results": []}))["results"] == []
