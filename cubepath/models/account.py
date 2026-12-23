from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

__all__ = ["AccountMe", "ProjectAccess", "ProjectAccessProject"]


@dataclass
class ProjectAccessProject:
    id: int = 0
    name: str = ""
    # Level of a project collaborator in this project (viewer, editor, admin); None otherwise.
    role: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProjectAccessProject:
        return cls(id=data.get("id", 0), name=data.get("name") or "", role=data.get("role"))


@dataclass
class ProjectAccess:
    """``project_access`` of ``GET /account/me``: the projects the credential reaches."""

    # "all" (every project of the organization) or "selected" (only ``projects``)
    mode: str = ""
    projects: list[ProjectAccessProject] = field(default_factory=list)
    # True when the token itself is limited to projects
    token_limited: bool = False
    # Set for a project collaborator only: whether it may create resources that cost money
    may_spend: bool | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProjectAccess:
        return cls(
            mode=data.get("mode") or "",
            projects=[ProjectAccessProject.from_dict(p) for p in data.get("projects") or []],
            token_limited=data.get("token_limited") is True,
            may_spend=data.get("may_spend"),
        )


@dataclass
class AccountMe:
    """The part of ``GET /account/me`` the SDK models."""

    id: int = 0
    username: str = ""
    email: str = ""
    role: str | None = None
    active_organization_id: int | None = None
    # None when the API did not send it
    project_access: ProjectAccess | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AccountMe:
        access = data.get("project_access")
        return cls(
            id=data.get("id", 0),
            username=data.get("username") or "",
            email=data.get("email") or "",
            role=data.get("role"),
            active_organization_id=data.get("active_organization_id"),
            project_access=ProjectAccess.from_dict(access) if isinstance(access, dict) else None,
        )
