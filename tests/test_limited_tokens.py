from __future__ import annotations

import httpx
import pytest

from cubepath import APIError, CubePathClient, is_forbidden, is_not_found


def make(handler):
    return CubePathClient(
        "tok",
        max_retries=0,
        rate_limit_interval=0,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def test_limited_is_sticky_and_noted_on_errors():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if len(calls) == 1:
            return httpx.Response(403, json={"detail": "no"}, headers={"X-CubePath-Limited": "projects"})
        return httpx.Response(200, json=[])

    c = make(handler)
    assert c.limited is False
    with pytest.raises(APIError) as ei:
        c.projects.list()
    assert is_forbidden(ei.value) and ei.value.is_forbidden() and not is_not_found(ei.value)
    assert c.limited is True
    c.projects.list()
    assert c.limited is True


def test_not_limited_without_header():
    c = make(lambda r: httpx.Response(200, json=[]))
    c.projects.list()
    assert c.limited is False


@pytest.mark.parametrize("limited", [False, True])
def test_get_not_found_is_typed(limited):
    headers = {"X-CubePath-Limited": "projects"} if limited else {}
    c = make(lambda r: httpx.Response(200, json=[], headers=headers))
    c.projects.list()
    for call in (lambda: c.vps.get(7), lambda: c.projects.get("7")):
        with pytest.raises(APIError) as ei:
            call()
        assert is_not_found(ei.value)
        assert ("outside the projects" in str(ei.value)) is limited


def test_account_me():
    body = {
        "id": 3,
        "username": "u",
        "email": "u@example.com",
        "role": "collaborator",
        "active_organization_id": 9,
        "project_access": {
            "mode": "selected",
            "projects": [{"id": 5, "name": "web", "role": "editor"}, {"id": 6, "name": "db", "role": None}],
            "token_limited": True,
            "may_spend": False,
        },
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/account/me"
        return httpx.Response(200, json=body, headers={"X-CubePath-Limited": "projects"})

    c = make(handler)
    me = c.account.me()
    pa = me.project_access
    assert pa is not None and pa.mode == "selected" and pa.token_limited and pa.may_spend is False
    assert [(p.id, p.role) for p in pa.projects] == [(5, "editor"), (6, None)]
    assert c.limited is True


def test_account_me_without_project_access():
    c = make(lambda r: httpx.Response(200, json={"id": 1}))
    assert c.account.me().project_access is None
