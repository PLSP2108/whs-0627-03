import io
import shutil
import tempfile

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import User
from products.models import Product
from .models import ModerationEvent, Report


TEST_PASSWORD = "Safe-report-passphrase-74!"
VALID_REASON = "거래 정책을 반복적으로 위반한 정황이 있어 신고합니다."


def make_image():
    output = io.BytesIO()
    Image.new("RGB", (20, 20), (23, 107, 77)).save(output, format="JPEG")
    return SimpleUploadedFile("report-product.jpg", output.getvalue(), content_type="image/jpeg")


@override_settings(REPORT_BLOCK_THRESHOLD=3, REPORT_RATE_LIMIT_PER_HOUR=10)
class ModerationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.media_root = tempfile.mkdtemp()
        self.storage_override = override_settings(
            MEDIA_ROOT=self.media_root,
            STORAGES={
                "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
                "staticfiles": {
                    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
                },
            },
        )
        self.storage_override.enable()
        self.target = User.objects.create_user(
            username="reported_user", email="reported@example.com", password=TEST_PASSWORD
        )
        self.reporters = [
            User.objects.create_user(
                username=f"reporter_{index}",
                email=f"reporter-{index}@example.com",
                password=TEST_PASSWORD,
            )
            for index in range(1, 5)
        ]
        self.product = Product.objects.create(
            owner=self.target,
            name="신고 대상 상품",
            description="정책 위반 여부를 확인할 상품입니다.",
            price=15000,
            image=make_image(),
        )

    def tearDown(self):
        self.storage_override.disable()
        shutil.rmtree(self.media_root, ignore_errors=True)
        cache.clear()

    def submit_user_report(self, reporter):
        self.client.force_login(reporter)
        return self.client.post(
            reverse("moderation:report_user", args=[self.target.username]),
            {"reason": VALID_REASON},
        )

    def submit_product_report(self, reporter):
        self.client.force_login(reporter)
        return self.client.post(
            reverse("moderation:report_product", args=[self.product.public_id]),
            {"reason": VALID_REASON},
        )

    def test_report_pages_require_login_and_csrf(self):
        user_url = reverse("moderation:report_user", args=[self.target.username])
        self.assertEqual(self.client.get(user_url).status_code, 302)

        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.reporters[0])
        response = csrf_client.post(user_url, {"reason": VALID_REASON})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Report.objects.count(), 0)

    def test_short_reason_is_rejected(self):
        self.client.force_login(self.reporters[0])
        response = self.client.post(
            reverse("moderation:report_user", args=[self.target.username]),
            {"reason": "짧은 사유"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Report.objects.count(), 0)

    def test_self_and_own_product_reports_are_not_allowed(self):
        self.client.force_login(self.target)
        self.assertEqual(
            self.client.get(
                reverse("moderation:report_user", args=[self.target.username])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                reverse("moderation:report_product", args=[self.product.public_id])
            ).status_code,
            404,
        )

    def test_same_user_cannot_report_same_target_twice(self):
        first = self.submit_user_report(self.reporters[0])
        second = self.submit_user_report(self.reporters[0])
        self.assertRedirects(first, reverse("moderation:my_reports"))
        self.assertEqual(second.status_code, 200)
        self.assertContains(second, "이미 신고한 사용자")
        self.assertEqual(Report.objects.filter(target_user=self.target).count(), 1)

    def test_three_unique_user_reports_make_account_dormant(self):
        for reporter in self.reporters[:3]:
            response = self.submit_user_report(reporter)
            self.assertRedirects(response, reverse("moderation:my_reports"))

        self.target.refresh_from_db()
        self.assertFalse(self.target.is_active)
        self.assertEqual(
            Report.objects.filter(
                target_user=self.target, status=Report.Status.AUTO_ACTIONED
            ).count(),
            3,
        )
        event = ModerationEvent.objects.get(target_user=self.target)
        self.assertEqual(event.action, ModerationEvent.Action.USER_DORMANT)
        self.assertEqual(event.unique_report_count, 3)
        self.assertEqual(
            self.client.get(reverse("accounts:profile", args=[self.target.username])).status_code,
            404,
        )
        self.assertNotContains(self.client.get(reverse("products:list")), self.product.name)
        self.assertEqual(
            self.client.get(reverse("products:detail", args=[self.product.public_id])).status_code,
            404,
        )

    def test_three_unique_product_reports_block_product(self):
        for reporter in self.reporters[:3]:
            response = self.submit_product_report(reporter)
            self.assertRedirects(response, reverse("moderation:my_reports"))

        self.product.refresh_from_db()
        self.assertEqual(self.product.status, Product.Status.BLOCKED)
        event = ModerationEvent.objects.get(target_product=self.product)
        self.assertEqual(event.action, ModerationEvent.Action.PRODUCT_BLOCKED)
        self.assertEqual(event.unique_report_count, 3)
        self.assertNotContains(self.client.get(reverse("products:list")), self.product.name)
        self.assertEqual(
            self.client.get(reverse("products:detail", args=[self.product.public_id])).status_code,
            404,
        )

    def test_my_reports_only_shows_current_user_and_encodes_reason(self):
        malicious_reason = '<script>alert("report")</script> 구체적인 신고 사유입니다.'
        self.client.force_login(self.reporters[0])
        self.client.post(
            reverse("moderation:report_user", args=[self.target.username]),
            {"reason": malicious_reason},
        )
        self.client.force_login(self.reporters[1])
        self.client.post(
            reverse("moderation:report_product", args=[self.product.public_id]),
            {"reason": VALID_REASON},
        )

        self.client.force_login(self.reporters[0])
        response = self.client.get(reverse("moderation:my_reports"))
        self.assertContains(response, "사용자 reported_user")
        self.assertNotContains(response, "상품 신고 대상 상품")
        self.assertNotContains(response, '<script>alert("report")</script>')
        self.assertContains(response, "&lt;script&gt;")

    @override_settings(REPORT_RATE_LIMIT_PER_HOUR=2, REPORT_BLOCK_THRESHOLD=99)
    def test_report_rate_limit(self):
        reporter = self.reporters[0]
        targets = [
            User.objects.create_user(
                username=f"rate_target_{index}",
                email=f"rate-target-{index}@example.com",
                password=None,
            )
            for index in range(3)
        ]
        self.client.force_login(reporter)
        for target in targets[:2]:
            response = self.client.post(
                reverse("moderation:report_user", args=[target.username]),
                {"reason": VALID_REASON},
            )
            self.assertEqual(response.status_code, 302)
        response = self.client.post(
            reverse("moderation:report_user", args=[targets[2].username]),
            {"reason": VALID_REASON},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "신고 요청이 너무 많습니다")
        self.assertEqual(Report.objects.filter(reporter=reporter).count(), 2)

