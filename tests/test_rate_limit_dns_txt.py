from __future__ import annotations

import httpx
import pytest

from cubepath import CubePathClient
from cubepath.exceptions import APIError
from cubepath.models import DNSZone


def make_client(handler, max_retries: int = 3) -> CubePathClient:
    return CubePathClient(
        "test-token",
        base_url="https://api.test",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        rate_limit_interval=0,
        max_retries=max_retries,
        retry_wait_min=0,
        retry_wait_max=0,
    )


def test_long_retry_after_is_not_retried():
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(
            429, headers={"Retry-After": "86400"}, json={"detail": "You can release at most 3 floating IPs per day"}
        )

    with pytest.raises(APIError) as exc:
        make_client(handler).request("DELETE", "/floating_ips/x")
    assert len(calls) == 1
    assert exc.value.status_code == 429
    assert exc.value.retry_after == 86400
    assert "3 floating IPs per day" in exc.value.detail


def test_short_retry_after_is_honoured(monkeypatch):
    slept: list[float] = []
    monkeypatch.setattr("cubepath.client.time.sleep", slept.append)
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "2"}, json={"detail": "slow down"})
        return httpx.Response(200, json={"ok": True})

    assert make_client(handler).request("GET", "/x") == {"ok": True}
    assert 2.0 in slept


def test_zone_verification_txt_fields():
    z = DNSZone.from_dict(
        {"uuid": "z", "verification_txt_name": "_cubepath-verify.example.com", "verification_txt_value": "abc"}
    )
    assert z.verification_txt_name == "_cubepath-verify.example.com"
    assert z.verification_txt_value == "abc"
    none = DNSZone.from_dict({"uuid": "z", "verification_txt_name": None})
    assert none.verification_txt_name is None and none.verification_txt_value is None
