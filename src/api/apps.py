from django.apps import AppConfig


class ApiConfig(AppConfig):
    name = "api"

    def ready(self):
        from api.auth_protection import configure_auth_protection_metrics

        configure_auth_protection_metrics()
        # Import signal receivers so lockout events are logged and metered.
        from api import auth_protection  # noqa: F401
