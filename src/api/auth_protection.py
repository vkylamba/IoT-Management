"""Login lockout helpers built on django-axes."""

import logging

from axes.handlers.proxy import AxesProxyHandler
from axes.helpers import get_client_ip_address, get_client_username
from axes.signals import user_locked_out
from django.conf import settings
from django.dispatch import receiver
from django.http import JsonResponse

from api.metrics import (
    AUTH_LOGIN_ATTEMPTS,
    AUTH_LOGIN_BLOCKED,
    AUTH_LOGIN_LOCKOUTS,
    observe_auth_lockout_config,
)

logger = logging.getLogger("api.auth")

AUTH_LOCKOUT_PATH_PREFIXES = (
    "/api/api-token-auth",
    "/admin/login",
)


def get_axes_username(request, credentials):
    """Resolve the username from DRF JSON credentials or the request body."""
    credentials = credentials or {}
    username = credentials.get(getattr(settings, "AXES_USERNAME_FORM_FIELD", "username"))
    if username:
        return username

    data = getattr(request, "data", None)
    if isinstance(data, dict):
        username = data.get("username")
        if username:
            return username

    post_data = getattr(request, "POST", None)
    if post_data:
        return post_data.get("username")
    return None


def get_request_ip(request):
    try:
        return get_client_ip_address(request)
    except Exception:
        return request.META.get("REMOTE_ADDR")


def cooloff_seconds():
    cooloff = getattr(settings, "AXES_COOLOFF_TIME", None)
    if cooloff is None:
        return 0
    if hasattr(cooloff, "total_seconds"):
        return int(cooloff.total_seconds())
    return int(float(cooloff) * 3600)


def lockout_payload():
    minutes = max(1, int(round(cooloff_seconds() / 60.0))) if cooloff_seconds() else None
    if minutes:
        message = (
            "Too many failed login attempts. "
            f"This user or IP is blocked for {minutes} minutes."
        )
    else:
        message = "Too many failed login attempts. This user or IP is blocked."
    return {
        "success": False,
        "error": message,
        "locked": True,
        "retry_after_seconds": cooloff_seconds() or None,
    }


def lockout_response(request, credentials=None, *args, **kwargs):
    payload = lockout_payload()
    response = JsonResponse(payload, status=settings.AXES_HTTP_RESPONSE_CODE)
    retry_after = payload.get("retry_after_seconds")
    if retry_after:
        response["Retry-After"] = str(retry_after)
    return response


def is_auth_lockout_path(path):
    path = path or ""
    return any(path.startswith(prefix) for prefix in AUTH_LOCKOUT_PATH_PREFIXES)


def is_login_locked(request, username=None):
    if not getattr(settings, "AXES_ENABLED", True):
        return False
    credentials = {}
    if username:
        credentials["username"] = username
    return not AxesProxyHandler.is_allowed(request, credentials)


def record_login_attempt(result):
    AUTH_LOGIN_ATTEMPTS.labels(result=result).inc()


def record_blocked_auth_request(endpoint):
    AUTH_LOGIN_BLOCKED.labels(endpoint=endpoint).inc()
    AUTH_LOGIN_ATTEMPTS.labels(result="locked").inc()


def log_login_event(level, message, request, username=None, **extra):
    log = getattr(logger, level)
    details = {
        "username": username or get_client_username(request, {"username": username}),
        "ip_address": get_request_ip(request),
        "path": getattr(request, "path", ""),
    }
    details.update(extra)
    log(
        "%s username=%s ip=%s path=%s%s",
        message,
        details.get("username"),
        details.get("ip_address"),
        details.get("path"),
        "".join(f" {key}={value}" for key, value in extra.items()),
    )


@receiver(user_locked_out)
def handle_user_locked_out(sender, request, username, ip_address, **kwargs):
    AUTH_LOGIN_LOCKOUTS.labels(reason="consecutive_failures").inc()
    logger.warning(
        "Login lockout triggered username=%s ip=%s path=%s failure_limit=%s cooloff_seconds=%s",
        username,
        ip_address,
        getattr(request, "path", ""),
        getattr(settings, "AXES_FAILURE_LIMIT", None),
        cooloff_seconds(),
    )


def configure_auth_protection_metrics():
    observe_auth_lockout_config(
        getattr(settings, "AXES_FAILURE_LIMIT", 3),
        cooloff_seconds(),
    )
