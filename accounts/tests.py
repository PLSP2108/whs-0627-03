from datetime import timedelta

from django.contrib.auth.hashers import identify_hasher
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import LoginAttempt, User
from .security import get_client_ip, login_attempt_key


TEST_PASSWORD = "Safe-market-passphrase-47!"


class RegistrationTests(TestCase):
    def test_registration_creates_user_with_argon2_password(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "safe_user",
                "email": "SAFE@example.com",
                "introduction": " 안녕하세요 ",
                "password1": TEST_PASSWORD,
                "password2": TEST_PASSWORD,
            },
        )
        self.assertRedirects(response, reverse("accounts:login"))
        user = User.objects.get(username="safe_user")
        self.assertEqual(user.email, "safe@example.com")
        self.assertEqual(user.introduction, "안녕하세요")
        self.assertNotEqual(user.password, TEST_PASSWORD)
        self.assertEqual(identify_hasher(user.password).algorithm, "argon2")

    def test_username_is_case_insensitively_unique(self):
        User.objects.create_user(username="neighbor", email="one@example.com", password=TEST_PASSWORD)
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "NEIGHBOR",
                "email": "two@example.com",
                "password1": TEST_PASSWORD,
                "password2": TEST_PASSWORD,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "영문 소문자")
        self.assertEqual(User.objects.count(), 1)

    def test_invalid_username_is_rejected(self):
        response = self.client.post(
            reverse("accounts:register"),
            {
                "username": "<script>",
                "email": "xss@example.com",
                "password1": TEST_PASSWORD,
                "password2": TEST_PASSWORD,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), 0)

    def test_registration_requires_csrf_token(self):
        csrf_client = Client(enforce_csrf_checks=True)
        response = csrf_client.post(reverse("accounts:register"), {})
        self.assertEqual(response.status_code, 403)


class AuthenticationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="tester", email="tester@example.com", password=TEST_PASSWORD
        )

    def test_login_and_logout_flow(self):
        response = self.client.post(
            reverse("accounts:login"), {"username": "tester", "password": TEST_PASSWORD}
        )
        self.assertRedirects(response, reverse("accounts:my_page"))
        response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(response, reverse("home"))

    def test_login_rate_limit_blocks_after_five_failures(self):
        url = reverse("accounts:login")
        for _ in range(5):
            response = self.client.post(url, {"username": "tester", "password": "wrong-password"})
        self.assertContains(response, "로그인 시도가 너무 많습니다")

        response = self.client.post(url, {"username": "tester", "password": TEST_PASSWORD})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_expired_login_lock_allows_valid_login(self):
        request = type("Request", (), {"META": {"REMOTE_ADDR": "127.0.0.1"}})()
        key = login_attempt_key(request, "tester")
        LoginAttempt.objects.create(
            key=key,
            failures=5,
            window_started_at=timezone.now() - timedelta(minutes=30),
            locked_until=timezone.now() - timedelta(seconds=1),
        )
        response = self.client.post(
            reverse("accounts:login"), {"username": "tester", "password": TEST_PASSWORD}
        )
        self.assertRedirects(response, reverse("accounts:my_page"))
        self.assertFalse(LoginAttempt.objects.filter(pk=key).exists())


class ProfileTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="profile_user",
            email="private@example.com",
            password=TEST_PASSWORD,
            introduction="동네 이웃입니다.",
        )

    def test_public_profile_does_not_expose_email(self):
        response = self.client.get(reverse("accounts:profile", args=[self.user.username]))
        self.assertContains(response, self.user.username)
        self.assertContains(response, "동네 이웃입니다")
        self.assertNotContains(response, self.user.email)

    def test_inactive_profile_returns_404(self):
        self.user.is_active = False
        self.user.save()
        response = self.client.get(reverse("accounts:profile", args=[self.user.username]))
        self.assertEqual(response.status_code, 404)

    def test_my_page_requires_login(self):
        response = self.client.get(reverse("accounts:my_page"))
        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={reverse('accounts:my_page')}",
        )

    def test_user_can_update_own_introduction(self):
        self.client.login(username="profile_user", password=TEST_PASSWORD)
        response = self.client.post(
            reverse("accounts:my_page"), {"introduction": "  새로운 소개입니다.  "}
        )
        self.assertRedirects(response, reverse("accounts:my_page"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.introduction, "새로운 소개입니다.")

    def test_password_change_keeps_current_session(self):
        self.client.login(username="profile_user", password=TEST_PASSWORD)
        new_password = "Another-secure-passphrase-89!"
        response = self.client.post(
            reverse("accounts:password_change"),
            {
                "old_password": TEST_PASSWORD,
                "new_password1": new_password,
                "new_password2": new_password,
            },
        )
        self.assertRedirects(response, reverse("accounts:my_page"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(new_password))
        self.assertIn("_auth_user_id", self.client.session)


class SecurityHeaderTests(TestCase):
    def test_clickjacking_and_content_type_headers(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")

    @override_settings(DEBUG=False, SECURE_SSL_REDIRECT=False)
    def test_internal_error_details_are_not_rendered(self):
        response = self.client.get("/does-not-exist/")
        self.assertEqual(response.status_code, 404)
        self.assertNotContains(response, "Traceback", status_code=404)

    def test_untrusted_proxy_header_is_ignored(self):
        request = type(
            "Request",
            (),
            {"META": {"REMOTE_ADDR": "203.0.113.10", "HTTP_X_REAL_IP": "198.51.100.7"}},
        )()
        self.assertEqual(get_client_ip(request), "203.0.113.10")

    def test_trusted_local_proxy_can_supply_client_ip(self):
        request = type(
            "Request",
            (),
            {"META": {"REMOTE_ADDR": "127.0.0.1", "HTTP_X_REAL_IP": "198.51.100.7"}},
        )()
        self.assertEqual(get_client_ip(request), "198.51.100.7")
