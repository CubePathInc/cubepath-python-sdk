from __future__ import annotations

import random
import time
from typing import Any, Callable
from urllib.parse import unquote

import httpx

from cubepath.exceptions import APIError

DEFAULT_BASE_URL = "https://api.cubepath.com"
SDK_VERSION = "0.24.0"
CLIENT_NAME = "cubepath-python-sdk"
CLIENT_HEADER = "X-CubePath-Client"
# Set by the API on every answer to a token limited to projects (any status).
LIMITED_HEADER = "X-CubePath-Limited"
DEFAULT_TIMEOUT = 30.0
DEFAULT_MAX_RETRIES = 3
DEFAULT_RETRY_WAIT_MIN = 1.0
DEFAULT_RETRY_WAIT_MAX = 30.0
DEFAULT_RATE_LIMIT_INTERVAL = 0.1  # 10 req/s


DEFAULT_AI_GATEWAY_BASE_URL = "https://ai-gateway.cubepath.com"


# Longest Retry-After (seconds) a 429 is retried for; a longer wait is raised to the caller.
MAX_RATE_LIMIT_WAIT = 30


def _validate_path(path: str) -> None:
    """Refuse request paths that could be redirected to another endpoint.

    Rejects a path that does not start with "/", has a "." or ".." segment (also percent-encoded),
    or contains "#", a backslash, whitespace or a control character ("#", backslash and
    controls also when percent-encoded).
    A query string after the first "?" is not checked.
    """
    path_part = path.split("?", 1)[0]
    if not path_part.startswith("/"):
        raise ValueError(f"invalid request path {path!r}: must start with '/'")
    for segment in path_part.split("/"):
        if unquote(segment) in (".", ".."):
            raise ValueError(f"invalid request path {path!r}: '.' and '..' segments are not allowed")
    # Whitespace is refused only as typed; an encoded space (%20) is a legitimate id character.
    for ch in path_part:
        if ch in "#\\" or ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F:
            raise ValueError(f"invalid request path {path!r}: contains a forbidden character")
    for ch in unquote(path_part):
        if ch in "#\\" or ord(ch) < 0x20 or ord(ch) == 0x7F:
            raise ValueError(f"invalid request path {path!r}: contains a forbidden character")


class CubePathClient:
    """CubePath API client — Python equivalent of the Go SDK."""

    def __init__(
        self,
        api_token: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        ai_gateway_base_url: str = DEFAULT_AI_GATEWAY_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        retry_wait_min: float = DEFAULT_RETRY_WAIT_MIN,
        retry_wait_max: float = DEFAULT_RETRY_WAIT_MAX,
        rate_limit_interval: float = DEFAULT_RATE_LIMIT_INTERVAL,
        http_client: httpx.Client | None = None,
        user_agent: str | None = None,
    ) -> None:
        self._api_token = api_token
        self._base_url = base_url.rstrip("/")
        self._max_retries = max_retries
        self._retry_wait_min = retry_wait_min
        self._retry_wait_max = retry_wait_max
        self._rate_limit_interval = rate_limit_interval
        self._last_request_time: float = 0.0
        self._user_agent = user_agent or f"cubepath-sdk-python/{SDK_VERSION}"
        self._limited = False

        if http_client is not None:
            self._http = http_client
        else:
            transport = httpx.HTTPTransport(
                retries=0,  # we handle retries ourselves
            )
            self._http = httpx.Client(
                timeout=timeout,
                transport=transport,
            )

        # Lazy-init services
        from cubepath.services.account import AccountService
        from cubepath.services.ai_gateway import AIGatewayService
        from cubepath.services.alerts import AlertService
        from cubepath.services.baremetal import BaremetalService
        from cubepath.services.cdn import CDNService
        from cubepath.services.ddos import DDoSMitigationService, DDoSService
        from cubepath.services.dns import DNSService
        from cubepath.services.firewall import FirewallService
        from cubepath.services.floating_ips import FloatingIPService
        from cubepath.services.kubernetes import KubernetesService
        from cubepath.services.load_balancer import LoadBalancerService
        from cubepath.services.managed_databases import ManagedDatabaseService
        from cubepath.services.nat_gateway import NATGatewayService
        from cubepath.services.networks import NetworkService
        from cubepath.services.object_storage import ObjectStorageService
        from cubepath.services.pricing import PricingService
        from cubepath.services.projects import ProjectService
        from cubepath.services.spot import SpotService
        from cubepath.services.ssh_keys import SSHKeyService
        from cubepath.services.transcoder import TranscoderService
        from cubepath.services.vps import VPSService

        self.account = AccountService(self)
        self.projects = ProjectService(self)
        self.ssh_keys = SSHKeyService(self)
        self.vps = VPSService(self)
        self.spot = SpotService(self)
        self.baremetal = BaremetalService(self)
        self.networks = NetworkService(self)
        self.floating_ips = FloatingIPService(self)
        self.firewall = FirewallService(self)
        self.dns = DNSService(self)
        self.load_balancer = LoadBalancerService(self)
        self.nat_gateway = NATGatewayService(self)
        self.cdn = CDNService(self)
        self.object_storage = ObjectStorageService(self)
        self.kubernetes = KubernetesService(self)
        self.pricing = PricingService(self)
        self.ddos = DDoSService(self)
        self.ddos_mitigation = DDoSMitigationService(self)
        self.managed_databases = ManagedDatabaseService(self)
        self.alerts = AlertService(self)
        self.transcoder = TranscoderService(self)
        self.ai_gateway = AIGatewayService(self, base_url=ai_gateway_base_url)

    @property
    def limited(self) -> bool:
        """True once an answer carried ``X-CubePath-Limited``: the token is limited to projects.

        The API sends the header on every answer to such a token (2xx, 4xx and 5xx). It is False before the first
        answer, and once True it stays True for the life of the client. With a limited token a 404 also means
        "outside the projects of the token", and a call that creates a resource needs an explicit project id
        (without one the API answers 400 ``project.id_required``).
        """
        return self._limited

    def not_found(self, detail: str) -> APIError:
        """The 404 :class:`APIError` of a lookup the SDK does by listing (the API has no route for it)."""
        if self._limited:
            detail += " (or it is outside the projects this API token is limited to)"
        return APIError(404, "Not Found", detail)

    # ── HTTP helpers ──────────────────────────────────────────────

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": self._user_agent,
            # Names the product and version on every request, REST or GraphQL.
            CLIENT_HEADER: f"{CLIENT_NAME}/{SDK_VERSION}",
        }

    def _rate_limit(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_request_time
        if elapsed < self._rate_limit_interval:
            time.sleep(self._rate_limit_interval - elapsed)
        self._last_request_time = time.monotonic()

    def _backoff(self, attempt: int) -> float:
        wait: float = self._retry_wait_min * (2**attempt)
        wait = min(wait, self._retry_wait_max)
        jitter: float = random.uniform(0, wait * 0.5)  # noqa: S311
        return wait + jitter

    @staticmethod
    def _parse_error(response: httpx.Response) -> APIError:
        err = CubePathClient._parse_error_body(response)
        retry_after = response.headers.get("Retry-After", "")
        if retry_after.isdigit():
            err.retry_after = int(retry_after)
        return err

    @staticmethod
    def _parse_error_body(response: httpx.Response) -> APIError:
        try:
            body = response.json()
            # FastAPI-style {"detail": "..."} or {"message": "...", "detail": "..."}
            if isinstance(body, dict):
                detail = body.get("detail", "")
                message = body.get("message", str(detail) if detail else response.reason_phrase)
                if isinstance(detail, list):
                    detail = str(detail)
                return APIError(response.status_code, str(message), str(detail))
        except Exception:
            pass
        return APIError(response.status_code, response.reason_phrase, response.text)

    def _should_retry(self, status_code: int) -> bool:
        return status_code == 429 or status_code >= 500

    def request(
        self,
        method: str,
        path: str,
        *,
        json: Any | None = None,
        params: dict[str, Any] | None = None,
        raw: bool = False,
        files: dict[str, Any] | None = None,
        retry: bool = True,
        headers: dict[str, str] | None = None,
    ) -> Any:
        """Execute an API request with rate-limiting and retries.

        Returns parsed JSON (dict/list) or raw bytes when *raw=True*. ``files`` sends a
        multipart/form-data body instead of JSON. ``headers`` are added to the request headers.
        """
        extra_headers = headers
        _validate_path(path)
        url = f"{self._base_url}{path}"
        last_error: Exception | None = None

        max_retries = self._max_retries if retry else 0

        for attempt in range(max_retries + 1):
            self._rate_limit()
            headers = self._headers()
            if extra_headers:
                headers.update(extra_headers)
            if files is not None:
                # httpx sets the multipart boundary itself
                del headers["Content-Type"]
            try:
                resp = self._http.request(
                    method,
                    url,
                    headers=headers,
                    json=json,
                    params=params,
                    files=files,
                )
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt < max_retries:
                    time.sleep(self._backoff(attempt))
                    continue
                raise

            if resp.headers.get(LIMITED_HEADER):
                self._limited = True

            if resp.status_code >= 400:
                if self._should_retry(resp.status_code) and attempt < max_retries:
                    last_error = self._parse_error(resp)
                    wait = self._backoff(attempt)
                    retry_after = getattr(last_error, "retry_after", None)
                    if resp.status_code == 429 and retry_after:
                        # A long wait (a daily limit, say) is reported, not slept through.
                        if retry_after > MAX_RATE_LIMIT_WAIT:
                            raise last_error
                        wait = float(retry_after)
                    time.sleep(wait)
                    continue
                raise self._parse_error(resp)

            if raw:
                return resp.content

            if resp.status_code == 204 or not resp.content:
                return None

            return resp.json()

        raise last_error  # type: ignore[misc]

    # Convenience wrappers
    def get(self, path: str, *, params: dict[str, Any] | None = None) -> Any:
        return self.request("GET", path, params=params)

    def post(
        self,
        path: str,
        *,
        json: Any | None = None,
        params: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        return self.request("POST", path, json=json, params=params, files=files, headers=headers)

    def put(self, path: str, *, json: Any | None = None, params: dict[str, Any] | None = None) -> Any:
        return self.request("PUT", path, json=json, params=params)

    def patch(self, path: str, *, json: Any | None = None) -> Any:
        return self.request("PATCH", path, json=json)

    def delete(self, path: str, *, params: dict[str, Any] | None = None) -> Any:
        return self.request("DELETE", path, params=params)

    # extensions.code of a GraphQL error -> the HTTP status the REST route answered for the same failure.
    _GRAPHQL_STATUS = {
        "UNAUTHENTICATED": 401,
        "FORBIDDEN": 403,
        "NOT_FOUND": 404,
        "BAD_USER_INPUT": 400,
        "QUERY_TOO_COMPLEX": 400,
        "RATE_LIMITED": 429,
        "METRICS_UNAVAILABLE": 503,
        "INTERNAL_ERROR": 500,
    }

    @classmethod
    def _graphql_error(cls, errors: list[dict[str, Any]]) -> APIError:
        """The :class:`APIError` of the errors of a GraphQL answer; the first one with a known code decides."""
        first = next((e for e in errors if (e.get("extensions") or {}).get("code") in cls._GRAPHQL_STATUS), errors[0])
        extensions = first.get("extensions") or {}
        status = cls._GRAPHQL_STATUS.get(str(extensions.get("code")), 400)
        retry_after: int | None = None
        retry_ms = extensions.get("retryAfterMs")
        if status == 429 and isinstance(retry_ms, (int, float)) and retry_ms > 0:
            retry_after = -(-int(retry_ms) // 1000)  # seconds, rounded up
        return APIError(
            status,
            "GraphQL error",
            "; ".join(str(e.get("message", "")) for e in errors),
            retry_after=retry_after,
        )

    def graphql(
        self,
        query: str,
        variables: dict[str, Any] | None = None,
        *,
        partial: bool = False,
        ignore: Callable[[dict[str, Any], dict[str, Any]], bool] | None = None,
    ) -> dict[str, Any]:
        """Run a query against POST /graphql and return its ``data``.

        Same HTTP client, token, rate limit, retries and ``X-CubePath-Client`` header as the REST calls.
        A GraphQL error is raised as an :class:`APIError` whose status follows ``extensions.code``:
        UNAUTHENTICATED 401, FORBIDDEN 403, NOT_FOUND 404, BAD_USER_INPUT and QUERY_TOO_COMPLEX 400,
        RATE_LIMITED 429 (``retry_after`` from ``retryAfterMs``), METRICS_UNAVAILABLE 503, INTERNAL_ERROR 500.
        A RATE_LIMITED answer is retried after ``retryAfterMs`` like a 429 is, up to ``max_retries``, unless
        the wait is over 30 s. With ``partial=True`` the errors are ignored when the answer carries data
        (fields that failed are null). ``ignore(error, data)`` drops the errors of fields the caller did not
        need; when every error is dropped the partial data is returned.
        """
        body: dict[str, Any] = {"query": query}
        if variables:
            body["variables"] = variables
        attempt = 0
        while True:
            result: dict[str, Any] = self.post("/graphql", json=body) or {}
            errors = result.get("errors") or []
            data: dict[str, Any] = result.get("data") or {}
            if ignore is not None:
                errors = [e for e in errors if not ignore(e, data)]
            if not errors or (partial and data):
                return data
            err = self._graphql_error(errors)
            if err.status_code == 429 and attempt < self._max_retries:
                wait_ms = self._graphql_retry_ms(errors)
                if wait_ms is None or wait_ms <= MAX_RATE_LIMIT_WAIT * 1000:
                    time.sleep(wait_ms / 1000 if wait_ms is not None else self._backoff(attempt))
                    attempt += 1
                    continue
            raise err

    @classmethod
    def _graphql_retry_ms(cls, errors: list[dict[str, Any]]) -> float | None:
        """``retryAfterMs`` of the error that decides the status, when it carries one."""
        first = next((e for e in errors if (e.get("extensions") or {}).get("code") in cls._GRAPHQL_STATUS), errors[0])
        wait = (first.get("extensions") or {}).get("retryAfterMs")
        if isinstance(wait, (int, float)) and not isinstance(wait, bool) and wait >= 0:
            return float(wait)
        return None

    def get_raw(self, path: str, *, params: dict[str, Any] | None = None) -> bytes:
        result: bytes = self.request("GET", path, params=params, raw=True)
        return result

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> CubePathClient:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
