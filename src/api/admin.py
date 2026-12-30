from django.contrib import admin
from django.contrib.admin.sites import NotRegistered
from django.http import HttpRequest
from django.utils.translation import gettext_lazy as _

from axes.models import AccessAttempt, AccessFailureLog, AccessLog
from iot_server.admin_utils import DjongoSafeModelAdmin


class AxesAccessAttemptAdmin(DjongoSafeModelAdmin):
    list_display = (
        "attempt_time",
        "ip_address",
        "user_agent",
        "username",
        "path_info",
        "failures_since_start",
    )
    list_filter = ["path_info"]
    search_fields = ["ip_address", "username", "user_agent", "path_info"]
    fieldsets = (
        (None, {"fields": ("username", "path_info", "failures_since_start")}),
        (_("Form Data"), {"fields": ("get_data", "post_data")}),
        (_("Meta Data"), {"fields": ("user_agent", "ip_address", "http_accept")}),
    )
    readonly_fields = [
        "user_agent",
        "ip_address",
        "username",
        "http_accept",
        "path_info",
        "attempt_time",
        "get_data",
        "post_data",
        "failures_since_start",
    ]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False


class AxesAccessLogAdmin(DjongoSafeModelAdmin):
    list_display = (
        "attempt_time",
        "logout_time",
        "ip_address",
        "username",
        "user_agent",
        "path_info",
    )
    list_filter = ["path_info"]
    search_fields = ["ip_address", "user_agent", "username", "path_info"]
    fieldsets = (
        (None, {"fields": ("username", "path_info")}),
        (_("Meta Data"), {"fields": ("user_agent", "ip_address", "http_accept")}),
    )
    readonly_fields = [
        "user_agent",
        "ip_address",
        "username",
        "http_accept",
        "path_info",
        "attempt_time",
        "logout_time",
    ]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False


class AxesAccessFailureLogAdmin(DjongoSafeModelAdmin):
    list_display = (
        "attempt_time",
        "ip_address",
        "username",
        "user_agent",
        "path_info",
        "locked_out",
    )
    list_filter = ["locked_out", "path_info"]
    search_fields = ["ip_address", "user_agent", "username", "path_info"]
    fieldsets = (
        (None, {"fields": ("username", "path_info")}),
        (_("Meta Data"), {"fields": ("user_agent", "ip_address", "http_accept")}),
    )
    readonly_fields = [
        "user_agent",
        "ip_address",
        "username",
        "http_accept",
        "path_info",
        "attempt_time",
        "locked_out",
    ]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False


def register_djongo_safe_axes_admin():
    """Replace django-axes admin classes that crash on djongo date truncation."""
    for model, admin_class in (
        (AccessAttempt, AxesAccessAttemptAdmin),
        (AccessLog, AxesAccessLogAdmin),
        (AccessFailureLog, AxesAccessFailureLogAdmin),
    ):
        try:
            admin.site.unregister(model)
        except NotRegistered:
            pass
        admin.site.register(model, admin_class)


register_djongo_safe_axes_admin()
