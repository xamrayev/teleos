from __future__ import annotations

from typing import Any


class AgentOSError(Exception):
    pass


class APIError(AgentOSError):
    def __init__(self, status: int, detail: Any):
        self.status, self.detail = status, detail
        super().__init__(f"{status}: {detail}")


class AuthError(APIError):
    pass


class NotFound(APIError):
    pass


class PermissionDenied(APIError):
    pass


class ApprovalRequired(APIError):
    pass


def raise_for(status: int, detail: Any) -> None:
    if status < 400:
        return
    cls = {401: AuthError, 403: PermissionDenied, 404: NotFound}.get(status, APIError)
    if status == 409 and isinstance(detail, dict) and detail.get("error") == "approval_required":
        cls = ApprovalRequired
    raise cls(status, detail)
