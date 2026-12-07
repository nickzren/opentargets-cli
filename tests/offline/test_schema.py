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


def _type_names(envelope: dict[str, Any]) -> set[str]:
    return {entry["name"] for entry in envelope["data"]["schema_json"]["types"]}


def test_type_with_dependencies_adds_only_directly_referenced_types(schema_cli):
    _, alone = schema_cli(["type", "Target", "--schema-format", "json"])
    _, with_dependencies = schema_cli(["type", "Target", "--with-dependencies", "--schema-format", "json"])

    assert _type_names(alone) == {"Target"}
    # DiseaseAssociation is two steps from Target, so it is left out.
    assert _type_names(with_dependencies) == {"Target", "Page", "DiseaseAssociationPage"}


def test_category_slice_holds_seed_types_and_their_direct_references(schema_cli):
    exit_code, envelope = schema_cli(["schema", "--category", "targets", "--schema-format", "json"])

    assert exit_code == 0
    assert _type_names(envelope) == {"Target", "Page", "DiseaseAssociationPage"}


def test_category_slice_skips_seed_types_the_schema_lacks(schema_cli):
    exit_code, envelope = schema_cli(["schema", "--category", "associations", "--schema-format", "json"])

    assert exit_code == 0
    # TargetAssociation, TargetAssociationPage and AssociationSort are not in this schema.
    assert _type_names(envelope) == {
        "Target",
        "Page",
        "Disease",
        "DiseaseSynonym",
        "DiseaseAssociationPage",
        "DiseaseAssociation",
        "Score",
    }


def test_category_slice_sdl_shows_only_the_category_entry_points(schema_cli):
    _, envelope = schema_cli(["schema", "--category", "targets"])

    text = envelope["data"]["schema_text"]
    assert "target(ensemblId: String!): Target" in text
    assert "meta: Meta!" not in text
    assert "type Score" not in text
    assert "ot type <Name>" in envelope["data"]["notes"][0]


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
