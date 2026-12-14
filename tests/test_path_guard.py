from __future__ import annotations

import httpx
import pytest

from cubepath import CubePathClient


def make_client() -> tuple[CubePathClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"ok": True})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    return CubePathClient("tok", http_client=http, max_retries=0, rate_limit_interval=0), seen


@pytest.mark.parametrize(
    "path",
    [
        "/cdn/zones/123e4567-e89b-12d3-a456-426614174000",
        "/a/my.bucket",
        "/ddos/10.0.0.0/24",
        "/a/b?x=1",
        "/a/b?",
        "/a/b%2Fc",
        "/a/b%20c",
    ],
)
def test_valid_paths_are_requested(path: str) -> None:
    client, seen = make_client()
    client.request("GET", path)
    assert len(seen) == 1


@pytest.mark.parametrize(
    "path",
    [
        "/cdn/zones/../organization",
        "/cdn/zones/%2e%2e/x",
        "/cdn/zones/%2E./x",
        "/cdn/zones/.%2e/x",
        "/cdn/zones/./x",
        "/a/b#c",
        "/a/b%23c",
        "/a\\b",
        "/a%5Cb",
        "/a%5cb",
        "/a b",
        "/a\nb",
        "/a%0Ab",
        "/a%00b",
        "/a%7Fb",
        "a/b",
        "",
    ],
)
def test_invalid_paths_are_rejected_before_any_request(path: str) -> None:
    client, seen = make_client()
    with pytest.raises(ValueError, match="invalid request path"):
        client.request("DELETE", path)
    assert seen == []


def test_ai_gateway_rejects_bad_path() -> None:
    client, seen = make_client()
    with pytest.raises(ValueError):
        client.ai_gateway._request("GET", "/models/../x")
    with pytest.raises(ValueError):
        client.ai_gateway._stream_request("/a/%2e%2e/x")
    assert seen == []
