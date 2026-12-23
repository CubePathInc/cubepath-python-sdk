from __future__ import annotations

from typing import TYPE_CHECKING, Any

from cubepath.models.account import AccountMe

if TYPE_CHECKING:
    from cubepath.client import CubePathClient


class AccountService:
    def __init__(self, client: CubePathClient) -> None:
        self._client = client

    def me(self) -> AccountMe:
        """The account behind the token (``GET /account/me``, scope ``account:read``).

        ``project_access`` tells which projects the token reaches; for a token limited to projects it is
        ``mode="selected"`` with the effective projects and ``token_limited=True``.
        """
        data: dict[str, Any] = self._client.get("/account/me")
        return AccountMe.from_dict(data)
