"""Prometheus metrics for authentication and login lockouts."""

import hmac
import logging

from django.conf import settings
from django.http import HttpResponse, JsonResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, generate_latest
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed

logger = logging.getLogger("api.auth")

AUTH_LOGIN_ATTEMPTS = Counter(
    "auth_login_attempts_total",
    "Login attempts against the token authentication API.",
    ["result"],
)
AUTH_LOGIN_LOCKOUTS = Counter(
    "auth_login_lockouts_total",
    "Login lockouts triggered after consecutive failed attempts.",
    ["reason"],
)
AUTH_LOGIN_BLOCKED = Counter(
    "auth_login_blocked_requests_total",
    "Authentication API requests rejected because the user or IP is locked out.",
    ["endpoint"],
)
AUTH_LOGIN_FAILURE_LIMIT = Gauge(
    "auth_login_failure_limit",
    "Configured consecutive login failure limit before lockout.",
)
AUTH_LOGIN_COOLOFF_SECONDS = Gauge(
    "auth_login_cooloff_seconds",
    "Configured login lockout cool-off period in seconds.",
)


def observe_auth_lockout_config(failure_limit, cooloff_seconds):
    AUTH_LOGIN_FAILURE_LIMIT.set(failure_limit)
    AUTH_LOGIN_COOLOFF_SECONDS.set(cooloff_seconds)


def _authorization_token(request):
    header = request.META.get("HTTP_AUTHORIZATION", "")
    if not header:
        return ""
    parts = header.split(" ", 1)
    if len(parts) != 2:
        return ""
    scheme, token = parts[0].strip().lower(), parts[1].strip()
    if scheme in {"bearer", "token"}:
        return token
    return ""


def _metrics_token_matches(provided_token):
    expected_token = getattr(settings, "METRICS_TOKEN", "") or ""
    if not expected_token or not provided_token:
        return False
    if len(provided_token) != len(expected_token):
        return False
    return hmac.compare_digest(provided_token, expected_token)


def _admin_user_from_request(request):
    try:
        authenticated = TokenAuthentication().authenticate(request)
    except AuthenticationFailed:
        return None
    if not authenticated:
        return None

    user, _auth = authenticated
    if not user or not user.is_authenticated:
        return None
    if user.is_superuser or user.is_staff:
        return user
    if hasattr(user, "has_permission") and user.has_permission(settings.PERMISSIONS_ADMIN):
        return user
    return None


def metrics_view(request):
    provided_token = _authorization_token(request)
    if _metrics_token_matches(provided_token):
        return HttpResponse(generate_latest(), content_type=CONTENT_TYPE_LATEST)

    admin_user = _admin_user_from_request(request)
    if admin_user is not None:
        return HttpResponse(generate_latest(), content_type=CONTENT_TYPE_LATEST)

    logger.warning(
        "Rejected unauthenticated metrics request ip=%s path=%s",
        request.META.get("REMOTE_ADDR"),
        request.path,
    )
    if provided_token or request.META.get("HTTP_AUTHORIZATION"):
        return JsonResponse(
            {"detail": "You do not have permission to view metrics."},
            status=403,
        )
    response = JsonResponse(
        {"detail": "Authentication credentials were not provided."},
        status=401,
    )
    response["WWW-Authenticate"] = 'Bearer realm="metrics"'
    return response
