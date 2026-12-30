import json

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.authtoken.models import Token


User = get_user_model()


@override_settings(
    AXES_ENABLED=True,
    AXES_FAILURE_LIMIT=3,
    AXES_RESET_ON_SUCCESS=True,
)
class AuthLockoutTests(TestCase):
    def setUp(self):
        cache.clear()
        self.username = "lockout-user"
        self.password = "correct-password"
        self.user = User.objects.create_user(
            username=self.username,
            password=self.password,
            email="lockout-user@example.com",
        )

    def _login(self, password):
        return self.client.post(
            "/api/api-token-auth/",
            data=json.dumps({"username": self.username, "password": password}),
            content_type="application/json",
        )

    def test_three_invalid_logins_lock_the_user_and_ip(self):
        for _ in range(2):
            response = self._login("wrong-password")
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json()["error"], "Invalid username or password")

        locked_response = self._login("wrong-password")
        self.assertEqual(locked_response.status_code, 429)
        self.assertTrue(locked_response.json()["locked"])

        blocked_response = self._login(self.password)
        self.assertEqual(blocked_response.status_code, 429)
        self.assertTrue(blocked_response.json()["locked"])
        self.assertFalse(Token.objects.filter(user=self.user).exists())

    def test_successful_login_resets_consecutive_failures(self):
        self.assertEqual(self._login("wrong-password").status_code, 400)
        self.assertEqual(self._login("wrong-password").status_code, 400)

        success = self._login(self.password)
        self.assertEqual(success.status_code, 200)
        self.assertTrue(success.json()["success"])

        self.assertEqual(self._login("wrong-password").status_code, 400)
        self.assertEqual(self._login("wrong-password").status_code, 400)
        locked = self._login("wrong-password")
        self.assertEqual(locked.status_code, 429)

    def test_metrics_endpoint_requires_authentication(self):
        response = self.client.get("/metrics")
        self.assertEqual(response.status_code, 401)

        token = Token.objects.create(user=self.user)
        forbidden = self.client.get(
            "/metrics",
            HTTP_AUTHORIZATION=f"Token {token.key}",
        )
        self.assertEqual(forbidden.status_code, 403)

    @override_settings(METRICS_TOKEN="metrics-secret")
    def test_metrics_endpoint_exposes_login_counters(self):
        self._login("wrong-password")
        unauthorized = self.client.get("/metrics")
        self.assertEqual(unauthorized.status_code, 401)

        response = self.client.get(
            "/metrics",
            HTTP_AUTHORIZATION="Bearer metrics-secret",
        )
        self.assertEqual(response.status_code, 200)
        body = response.content.decode("utf-8")
        self.assertIn("auth_login_attempts_total", body)
        self.assertIn("auth_login_failure_limit", body)

    def test_admin_token_can_read_metrics(self):
        self.user.is_superuser = True
        self.user.save()
        token = Token.objects.create(user=self.user)
        response = self.client.get(
            "/metrics",
            HTTP_AUTHORIZATION=f"Token {token.key}",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("auth_login_attempts_total", response.content.decode("utf-8"))

    def test_axes_admin_changelist_loads_on_djongo(self):
        self.user.is_staff = True
        self.user.is_superuser = True
        self.user.save()
        self.client.force_login(self.user)

        response = self.client.get("/admin/axes/accessattempt/")
        self.assertEqual(response.status_code, 200)
