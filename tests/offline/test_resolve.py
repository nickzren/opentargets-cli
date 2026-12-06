from __future__ import annotations

from typing import Any

from opentargets_cli import cli as cli_module
from tests.conftest import STUB_META

CREDIBLE_SET_ID = "02d1c8d66a3d3154c541dee31714ffdd"


class _RecordingClient:
    """Answers each query with the canned response for its root field."""

    responses: dict[str, dict[str, Any]] = {}
    calls: list[tuple[str, dict[str, Any] | None]] = []

    def __init__(self, endpoint: str, timeout: int, user_agent: str) -> None:
        self.endpoint = endpoint

    def fetch_meta(self) -> dict[str, Any]:
        return dict(STUB_META)

    def execute(self, query: str, *, variables: dict[str, Any] | None = None, **_: Any) -> dict[str, Any]:
        type(self).calls.append((query, variables))
        for root_field, response in type(self).responses.items():
            if f"{root_field}(" in query:
                return response
        raise AssertionError(f"unexpected query: {query}")


def _use(monkeypatch, responses: dict[str, dict[str, Any]]) -> type[_RecordingClient]:
    _RecordingClient.responses = responses
    _RecordingClient.calls = []
    monkeypatch.setattr(cli_module, "OpenTargetsClient", _RecordingClient)
    return _RecordingClient


def test_entity_filter_is_sent_as_the_api_enum_value(monkeypatch, offline_cli, cli):
    client = _use(monkeypatch, {"mapIds": {"data": {"mapIds": {"total": 0, "mappings": []}}}})

    exit_code, envelope = cli(["resolve", "BRCA1", "--entity", "target", "--no-search-fallback"])

    assert exit_code == 0
    assert envelope["status"] == "not_found"
    (query, variables), = client.calls
    assert "$entityNames: [EntityType!]" in query
    assert variables == {"terms": ["BRCA1"], "entityNames": ["target"]}


def test_search_fallback_pages_with_the_page_input(monkeypatch, offline_cli, cli):
    client = _use(
        monkeypatch,
        {
            "mapIds": {"data": {"mapIds": {"total": 0, "mappings": [{"term": "x", "hits": None}]}}},
            "search": {"data": {"search": {"total": 0, "hits": []}}},
        },
    )

    exit_code, envelope = cli(["resolve", "x", "--entity", "disease", "--limit", "3"])

    assert exit_code == 0
    assert envelope["status"] == "not_found"
    query, variables = client.calls[-1]
    assert "$page: Page!" in query
    assert variables["page"] == {"index": 0, "size": 3}


def test_study_id_is_read_from_the_renamed_fields(monkeypatch, offline_cli, cli):
    _use(monkeypatch, {"study": {"data": {"study": {"id": "GCST004131", "traitFromSource": "Inflammatory bowel disease"}}}})

    exit_code, envelope = cli(["resolve", "GCST004131", "--entity", "study"])

    assert exit_code == 0
    assert envelope["data"]["resolution_method"] == "direct-id"
    assert envelope["data"]["candidates"] == [
        {
            "id": "GCST004131",
            "name": "GCST004131",
            "entity": "study",
            "category": ["study"],
            "score": 1.0,
            "description": "Inflammatory bowel disease",
        }
    ]


def test_credible_set_id_is_looked_up_directly(monkeypatch, offline_cli, cli):
    record = {
        "credibleSetId": CREDIBLE_SET_ID,
        "studyId": "GCST004131",
        "studyType": "gwas",
        "leadVariantId": "15_79904085_C_T",
    }
    client = _use(monkeypatch, {"credibleSet": {"data": {"credibleSet": record}}})

    exit_code, envelope = cli(["resolve", CREDIBLE_SET_ID])

    assert exit_code == 0
    assert envelope["status"] == "ok"
    (candidate,) = envelope["data"]["candidates"]
    assert (candidate["id"], candidate["entity"]) == (CREDIBLE_SET_ID, "credible_set")
    assert candidate["description"] == "gwas credible set of study GCST004131, lead variant 15_79904085_C_T"
    assert len(client.calls) == 1


def test_credible_sets_are_never_searched_by_name(monkeypatch, offline_cli, cli):
    """Open Targets search does not index credible sets, so only an ID can match."""
    client = _use(monkeypatch, {"credibleSet": {"data": {"credibleSet": None}}})

    for term in ("a locus near IL6R", "0" * 32):
        exit_code, envelope = cli(["resolve", term, "--entity", "credible_set"])
        assert exit_code == 0
        assert envelope["status"] == "not_found"
        assert envelope["data"]["resolution_method"] == "direct-id"

    assert all("credibleSet(" in query for query, _ in client.calls)
    assert len(client.calls) == 1


def test_a_query_the_api_rejects_reports_its_message(monkeypatch, offline_cli, cli):
    rejected = {"data": None, "errors": [{"message": 'Unknown field "id" on type "Variant".'}]}
    _use(monkeypatch, {"variant": rejected})

    exit_code, envelope = cli(["resolve", "1_154453788_C_T"])

    assert exit_code == 5
    assert envelope["error"]["code"] == "graphql"
    assert envelope["error"]["message"].endswith('did not return data: Unknown field "id" on type "Variant".')
    assert envelope["error"]["details"]["response"] == rejected
