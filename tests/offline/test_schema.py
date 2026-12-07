from __future__ import annotations

from typing import Any

import pytest
from graphql import build_schema

from opentargets_cli import cli as cli_module
from tests.conftest import StubClient

SCHEMA = build_schema(
    """
    type Query {
      target(ensemblId: String!): Target
      meta: Meta!
    }

    type Target {
      id: String!
      associatedDiseases(page: Page! = {index: 0, size: 10}): DiseaseAssociationPage!
    }

    input Page {
      index: Int! = 0
      size: Int! = 10
    }

    type DiseaseAssociationPage {
      count: Int!
      rows: [DiseaseAssociation!]!
    }

    type DiseaseAssociation {
      score: Float!
      datatypeScores: [Score!]!
      disease: Disease
    }

    type Score {
      id: String!
      score: Float!
    }

    type Disease {
      id: String!
      synonyms: [DiseaseSynonym!]
    }

    type DiseaseSynonym {
      relation: String!
      terms: [String!]!
    }

    type Meta {
      name: String!
    }
    """
)


class _SchemaClient(StubClient):
    def fetch_schema(self) -> Any:
        return SCHEMA


@pytest.fixture
def schema_cli(monkeypatch, offline_cli, cli):
    monkeypatch.setattr(cli_module, "OpenTargetsClient", _SchemaClient)
    return cli


def test_json_format_lists_field_arguments(schema_cli):
    exit_code, envelope = schema_cli(["type", "Target", "--schema-format", "json"])

    assert exit_code == 0
    (target,) = envelope["data"]["schema_json"]["types"]
    fields = {field["name"]: field for field in target["fields"]}
    assert fields["associatedDiseases"]["arguments"] == [{"name": "page", "type": "Page!"}]


def test_json_format_lists_query_field_arguments(schema_cli):
    exit_code, envelope = schema_cli(["schema", "--category", "targets", "--schema-format", "json"])

    assert exit_code == 0
    (target_field,) = envelope["data"]["schema_json"]["query_fields"]
    assert target_field == {
        "name": "target",
        "type": "Target",
        "arguments": [{"name": "ensemblId", "type": "String!"}],
    }
