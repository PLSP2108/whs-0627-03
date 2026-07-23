import uuid

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from chat.models import ChatMessage, Conversation
from moderation.models import Report
from products.models import Product
from wallet.models import Transfer

from .models import AdminAuditLog
from .services import review_report
from .views import ADMIN_AUTH_SESSION_KEY


User = get_user_model()
PASSWORD = "Secure-admin-password-73!"


class AdministrationSecurityTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="operator01", email="operator@example.com", password=PASSWORD, is_staff=True
        )
        self.user = User.objects.create_user(
            username="member01", email="member@example.com", password=PASSWORD
        )
        self.other = User.objects.create_user(
            username="member02", email="member2@example.com", password=PASSWORD
        )

    def authorize_admin(self, recent=True):
        self.client.force_login(self.admin)
        session = self.client.session
        session[ADMIN_AUTH_SESSION_KEY] = timezone.now().timestamp() if recent else 0
        session.save()

    def create_product(self):
        return Product.objects.create(
            owner=self.user, name="관리 대상 상품", description="상품 설명입니다.",
            price=1000, image="product-images/test.jpg"
        )

    def test_anonymous_redirected_and_nonstaff_forbidden_on_every_management_page(self):
        pages = ["dashboard", "users", "products", "reports", "messages", "transfers"]
        for name in pages:
            self.assertEqual(self.client.get(reverse(f"administration:{name}")).status_code, 302)
        self.client.force_login(self.user)
        for name in pages:
            self.assertEqual(self.client.get(reverse(f"administration:{name}")).status_code, 403)

    def test_admin_login_rejects_normal_user_and_marks_recent_auth_for_staff(self):
        response = self.client.post(reverse("administration:login"), {
            "username": self.user.username, "password": PASSWORD
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.wsgi_request.user.is_authenticated)
        response = self.client.post(reverse("administration:login"), {
            "username": self.admin.username, "password": PASSWORD
        })
        self.assertRedirects(response, reverse("administration:dashboard"))
        self.assertIn(ADMIN_AUTH_SESSION_KEY, self.client.session)

    def test_sensitive_action_requires_recent_password_confirmation(self):
        self.authorize_admin(recent=False)
        url = reverse("administration:user_status", args=[self.user.pk, User.AccountStatus.SUSPENDED])
        response = self.client.post(url, {"next": reverse("administration:users")})
        expected = f"{reverse('administration:reauthenticate')}?next=%2Fmanage%2Fusers%2F"
        self.assertRedirects(response, expected)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)

    def test_reauthentication_returns_to_list_and_requires_explicit_second_action(self):
        self.authorize_admin(recent=False)
        product = self.create_product()
        report = Report.objects.create(
            reporter=self.other, target_product=product, reason="재인증 흐름을 검증하는 신고 사유입니다."
        )
        action_url = reverse("administration:report_status", args=[report.pk, Report.Status.APPROVED])
        list_url = reverse("administration:reports")

        response = self.client.post(action_url, {"next": list_url})
        expected_reauth = f"{reverse('administration:reauthenticate')}?next=%2Fmanage%2Freports%2F"
        self.assertRedirects(response, expected_reauth)

        response = self.client.post(
            expected_reauth,
            {"password": PASSWORD, "next": list_url},
        )
        self.assertRedirects(response, list_url)
        report.refresh_from_db()
        self.assertEqual(report.status, Report.Status.RECEIVED)
        self.assertEqual(AdminAuditLog.objects.count(), 0)

        response = self.client.post(action_url, {"next": list_url})
        self.assertRedirects(response, list_url)
        report.refresh_from_db()
        self.assertEqual(report.status, Report.Status.APPROVED)
        self.assertEqual(AdminAuditLog.objects.count(), 1)

    def test_user_status_change_is_audited_without_password_or_balance(self):
        self.authorize_admin()
        url = reverse("administration:user_status", args=[self.user.pk, User.AccountStatus.SUSPENDED])
        self.client.post(url, {"next": reverse("administration:users")})
        self.user.refresh_from_db()
        log = AdminAuditLog.objects.get()
        self.assertFalse(self.user.is_active)
        self.assertEqual(self.user.account_status, User.AccountStatus.SUSPENDED)
        self.assertNotIn("password", log.before_state)
        self.assertNotIn("balance", log.after_state)

    def test_product_report_and_chat_actions_are_audited(self):
        self.authorize_admin()
        product = self.create_product()
        report = Report.objects.create(
            reporter=self.other, target_product=product, reason="충분히 구체적인 신고 사유입니다."
        )
        conversation = Conversation.objects.create(kind=Conversation.Kind.GLOBAL, slug="global")
        chat_message = ChatMessage.objects.create(
            conversation=conversation, sender=self.user, content="관리 대상 메시지"
        )
        self.client.post(reverse("administration:product_status", args=[product.pk, "blocked"]))
        self.client.post(reverse("administration:report_status", args=[report.pk, "approved"]))
        self.client.post(reverse("administration:message_visibility", args=[chat_message.pk, 1]))
        product.refresh_from_db(); report.refresh_from_db(); chat_message.refresh_from_db()
        self.assertEqual(product.status, Product.Status.BLOCKED)
        self.assertEqual(report.status, Report.Status.APPROVED)
        self.assertTrue(chat_message.is_hidden)
        self.assertEqual(AdminAuditLog.objects.count(), 3)

    def test_report_lock_query_does_not_join_nullable_targets(self):
        product = self.create_product()
        report = Report.objects.create(
            reporter=self.other, target_product=product, reason="PostgreSQL 행 잠금 회귀 테스트입니다."
        )
        with CaptureQueriesContext(connection) as captured:
            review_report(self.admin, report.pk, Report.Status.APPROVED)
        report_query = next(
            item["sql"] for item in captured.captured_queries
            if item["sql"].lstrip().upper().startswith("SELECT")
            and "moderation_report" in item["sql"]
        )
        self.assertNotIn("JOIN", report_query.upper())

    def test_processed_reports_cannot_be_reviewed_again(self):
        self.authorize_admin()
        for initial_status in (
            Report.Status.APPROVED,
            Report.Status.REJECTED,
            Report.Status.AUTO_ACTIONED,
        ):
            with self.subTest(initial_status=initial_status):
                product = self.create_product()
                report = Report.objects.create(
                    reporter=self.other,
                    target_product=product,
                    reason="처리 완료 신고의 재처리를 차단하는 테스트입니다.",
                    status=initial_status,
                )
                response = self.client.post(
                    reverse(
                        "administration:report_status",
                        args=[report.pk, Report.Status.APPROVED],
                    )
                )

                self.assertEqual(response.status_code, 400)
                report.refresh_from_db()
                product.refresh_from_db()
                self.assertEqual(report.status, initial_status)
                self.assertEqual(product.status, Product.Status.ACTIVE)

        self.assertEqual(AdminAuditLog.objects.count(), 0)

    def test_report_review_buttons_are_only_shown_for_received_reports(self):
        self.authorize_admin()
        received_product = self.create_product()
        processed_product = self.create_product()
        received = Report.objects.create(
            reporter=self.other,
            target_product=received_product,
            reason="접수된 신고에는 검토 버튼이 표시되어야 합니다.",
        )
        processed = Report.objects.create(
            reporter=self.other,
            target_product=processed_product,
            reason="처리된 신고에는 검토 버튼이 표시되지 않아야 합니다.",
            status=Report.Status.REJECTED,
        )

        response = self.client.get(reverse("administration:reports"))

        self.assertContains(
            response,
            reverse(
                "administration:report_status",
                args=[received.pk, Report.Status.APPROVED],
            ),
        )
        self.assertNotContains(
            response,
            reverse(
                "administration:report_status",
                args=[processed.pk, Report.Status.APPROVED],
            ),
        )
        self.assertNotContains(
            response,
            reverse(
                "administration:report_status",
                args=[processed.pk, Report.Status.REJECTED],
            ),
        )

    def test_actions_require_post_and_csrf(self):
        self.authorize_admin()
        url = reverse("administration:user_status", args=[self.user.pk, User.AccountStatus.SUSPENDED])
        self.assertEqual(self.client.get(url).status_code, 405)
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.admin)
        session = csrf_client.session
        session[ADMIN_AUTH_SESSION_KEY] = timezone.now().timestamp(); session.save()
        self.assertEqual(csrf_client.post(url).status_code, 403)

    def test_transfer_screen_is_read_only_and_audit_log_is_immutable(self):
        Transfer.objects.create(
            idempotency_key=uuid.uuid4(), sender=self.user, recipient=self.other, amount=500
        )
        self.authorize_admin()
        response = self.client.get(reverse("administration:transfers"))
        self.assertContains(response, "500")
        self.assertNotContains(response, "/manage/transfers/1/")
        log = AdminAuditLog.objects.create(
            actor=self.admin, action="test", target_type="test", target_id="1"
        )
        log.action = "changed"
        with self.assertRaises(ValidationError):
            log.save()
        with self.assertRaises(ValidationError):
            log.delete()
