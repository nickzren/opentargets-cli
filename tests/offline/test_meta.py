from __future__ import annotations

from opentargets_cli import cli as cli_module
from opentargets_cli.cli import version_string
from tests.conftest import StubClient


def test_versions_join_year_month_and_revision():
    assert version_string({"year": "26", "month": "12", "revision": "0"}) == "26.12.0"
    # A data release has no revision until it is reissued.
    assert version_string({"year": "26", "month": "12", "revision": ""}) == "26.12"
    assert version_string({"year": "26", "month": "12", "revision": "1"}) == "26.12.1"


def test_meta_reports_the_release_and_fetches_downloads_only_on_request(monkeypatch, offline_cli, cli):
    fetched = []

    class Client(StubClient):
        def fetch_downloads(self) -> str:
            fetched.append(True)
            return "stubbed-downloads"

    monkeypatch.setattr(cli_module, "OpenTargetsClient", Client)

    exit_code, envelope = cli(["meta", "--no-downloads"])
    assert exit_code == 0
    assert envelope["meta"]["api_version"] == "99.99.0"
    assert envelope["meta"]["data_version"] == "9999.99"
    assert envelope["data"] == {
        "name": "Open Targets platform API 99.99.0",
        "product": "PLATFORM",
        "data_namespace": "stub-namespace",
        "api_version": "99.99.0",
        "api_version_parts": {"year": "99", "month": "99", "revision": "0"},
        "data_version": "9999.99",
        "data_version_parts": {"year": "9999", "month": "99", "revision": ""},
    }
    assert fetched == []

    exit_code, envelope = cli(["meta"])
    assert exit_code == 0
    assert envelope["data"]["downloads"] == "stubbed-downloads"
    assert fetched == [True]
