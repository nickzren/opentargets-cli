from __future__ import annotations

import http.client
import io
import urllib.error

import pytest

from opentargets_cli.graphql_api import CLIError, OpenTargetsClient


class _Response:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return self.body


def _http_error(status_code: int, body: bytes, headers: dict[str, str] | None = None) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        url="https://example.test/graphql",
        code=status_code,
        msg="HTTP error",
        hdrs=headers or {},
        fp=io.BytesIO(body),
    )


def test_retryable_http_json_body_retries_before_returning(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    sleeps = []

    def fake_urlopen(request: object, timeout: int) -> _Response:
        calls.append((request, timeout))
        if len(calls) == 1:
            raise _http_error(429, b'{"errors":[{"message":"rate limited"}]}', {"Retry-After": "0"})
        return _Response(b'{"data":{"ok":true}}')

    monkeypatch.setattr("opentargets_cli.graphql_api.urllib.request.urlopen", fake_urlopen)
    monkeypatch.setattr("opentargets_cli.graphql_api.time.sleep", lambda delay: sleeps.append(delay))

    client = OpenTargetsClient("https://example.test/graphql", timeout=7, user_agent="ot-test")
    response = client.execute("query { ok }")

    assert response == {"data": {"ok": True}}
    assert len(calls) == 2
    assert sleeps == [0.0]


def test_retryable_http_json_body_exhaustion_is_network_error(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def fake_urlopen(request: object, timeout: int) -> _Response:
        calls.append((request, timeout))
        raise _http_error(503, b'{"errors":[{"message":"temporarily unavailable"}]}')

    monkeypatch.setattr("opentargets_cli.graphql_api.urllib.request.urlopen", fake_urlopen)
    monkeypatch.setattr("opentargets_cli.graphql_api.time.sleep", lambda delay: None)

    client = OpenTargetsClient("https://example.test/graphql", timeout=7, user_agent="ot-test")
    with pytest.raises(CLIError) as exc_info:
        client.execute("query { ok }")

    error = exc_info.value
    assert error.code == "network"
    assert error.exit_code == 3
    assert error.details["status_code"] == 503
    assert error.details["response"] == {"errors": [{"message": "temporarily unavailable"}]}
    assert len(calls) == 2


class _CutOffResponse(_Response):
    def read(self) -> bytes:
        raise http.client.IncompleteRead(self.body, 100)


def test_a_cut_off_response_is_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    responses = [_CutOffResponse(b'{"data":'), _Response(b'{"data":{"ok":true}}')]
    monkeypatch.setattr("opentargets_cli.graphql_api.urllib.request.urlopen", lambda request, timeout: responses.pop(0))

    client = OpenTargetsClient("https://example.test/graphql", timeout=7, user_agent="ot-test")

    assert client.execute("query { ok }") == {"data": {"ok": True}}
    assert responses == []


def test_a_response_cut_off_twice_is_a_network_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "opentargets_cli.graphql_api.urllib.request.urlopen",
        lambda request, timeout: _CutOffResponse(b'{"data":'),
    )

    client = OpenTargetsClient("https://example.test/graphql", timeout=7, user_agent="ot-test")
    with pytest.raises(CLIError) as exc_info:
        client.execute("query { ok }")

    assert exc_info.value.code == "network"
    assert exc_info.value.exit_code == 3
    assert "cut off" in exc_info.value.message


def test_provenance_does_not_download_the_downloads_catalogue(monkeypatch: pytest.MonkeyPatch) -> None:
    queries = []

    def fake_urlopen(request, timeout: int) -> _Response:
        queries.append(request.data.decode())
        return _Response(
            b'{"data":{"meta":{"name":"n","product":"PLATFORM","dataNamespace":"ns",'
            b'"apiVersion":{"year":"26","month":"12","revision":"0"},'
            b'"dataVersion":{"year":"26","month":"12","revision":""},"downloads":"big"}}}'
        )

    monkeypatch.setattr("opentargets_cli.graphql_api.urllib.request.urlopen", fake_urlopen)

    client = OpenTargetsClient("https://example.test/provenance", timeout=7, user_agent="ot-test")
    client.fetch_meta()
    assert "downloads" not in queries[0]

    assert client.fetch_downloads() == "big"
    assert "downloads" in queries[1]
