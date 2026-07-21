import io
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import User
from .models import Product


TEST_PASSWORD = "Safe-product-passphrase-52!"


def make_image(name="product.png", size=(40, 40), color=(23, 107, 77, 255)):
    output = io.BytesIO()
    Image.new("RGBA", size, color).save(output, format="PNG")
    return SimpleUploadedFile(name, output.getvalue(), content_type="image/png")


class MediaTestCase(TestCase):
    def setUp(self):
        super().setUp()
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
        self.user = User.objects.create_user(
            username="seller", email="seller@example.com", password=TEST_PASSWORD
        )

    def tearDown(self):
        self.storage_override.disable()
        shutil.rmtree(self.media_root, ignore_errors=True)
        super().tearDown()

    def create_product(self, **kwargs):
        defaults = {
            "owner": self.user,
            "name": "원목 테이블",
            "description": "사용감이 적은 작은 테이블입니다.",
            "price": 35000,
            "image": make_image(),
        }
        defaults.update(kwargs)
        return Product.objects.create(**defaults)


class ProductCreateTests(MediaTestCase):
    def test_login_is_required(self):
        response = self.client.get(reverse("products:create"))
        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={reverse('products:create')}",
        )

    def test_authenticated_user_can_create_product(self):
        self.client.login(username="seller", password=TEST_PASSWORD)
        response = self.client.post(
            reverse("products:create"),
            {
                "name": "  빈티지   조명  ",
                "price": 29000,
                "description": "  따뜻한 색의 조명입니다.  ",
                "image": make_image(),
            },
        )
        product = Product.objects.get()
        self.assertRedirects(response, reverse("products:detail", args=[product.public_id]))
        self.assertEqual(product.owner, self.user)
        self.assertEqual(product.name, "빈티지 조명")
        self.assertEqual(product.description, "따뜻한 색의 조명입니다.")
        self.assertTrue(product.image.name.startswith(f"product-images/{self.user.public_id}/"))

    def test_uploaded_image_is_reencoded_and_resized(self):
        self.client.login(username="seller", password=TEST_PASSWORD)
        response = self.client.post(
            reverse("products:create"),
            {
                "name": "큰 이미지 상품",
                "price": 1000,
                "description": "이미지 크기 조정 테스트",
                "image": make_image(size=(3000, 1000), color=(10, 20, 30, 255)),
            },
        )
        self.assertEqual(response.status_code, 302)
        product = Product.objects.get()
        with product.image.open("rb") as stored_file:
            with Image.open(stored_file) as stored_image:
                self.assertLessEqual(max(stored_image.size), 2048)
                self.assertEqual(stored_image.getexif(), {})

    def test_non_image_upload_is_rejected(self):
        self.client.login(username="seller", password=TEST_PASSWORD)
        response = self.client.post(
            reverse("products:create"),
            {
                "name": "잘못된 파일",
                "price": 1000,
                "description": "이미지가 아닌 파일",
                "image": SimpleUploadedFile(
                    "payload.jpg", b"<script>alert(1)</script>", content_type="image/jpeg"
                ),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Product.objects.count(), 0)

    def test_oversized_image_is_rejected(self):
        self.client.login(username="seller", password=TEST_PASSWORD)
        valid_png = make_image().read()
        oversized = SimpleUploadedFile(
            "large.png", valid_png + b"0" * (5 * 1024 * 1024), content_type="image/png"
        )
        response = self.client.post(
            reverse("products:create"),
            {
                "name": "용량 초과",
                "price": 1000,
                "description": "큰 파일 테스트",
                "image": oversized,
            },
        )
        self.assertContains(response, "5MB 이하")
        self.assertEqual(Product.objects.count(), 0)

    def test_create_requires_csrf_token(self):
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.user)
        response = csrf_client.post(reverse("products:create"), {})
        self.assertEqual(response.status_code, 403)

    def test_price_outside_allowed_range_is_rejected(self):
        self.client.login(username="seller", password=TEST_PASSWORD)
        for price in (-1, 1_000_000_001):
            with self.subTest(price=price):
                response = self.client.post(
                    reverse("products:create"),
                    {
                        "name": "가격 범위 테스트",
                        "price": price,
                        "description": "허용 범위를 벗어난 가격",
                        "image": make_image(),
                    },
                )
                self.assertEqual(response.status_code, 200)
        self.assertEqual(Product.objects.count(), 0)


class ProductPublicViewTests(MediaTestCase):
    def test_public_list_shows_only_active_product_names(self):
        active = self.create_product(name="공개 상품", price=12000)
        blocked = self.create_product(name="차단 상품", status=Product.Status.BLOCKED)
        deleted = self.create_product(name="삭제 상품", status=Product.Status.DELETED)

        response = self.client.get(reverse("products:list"))
        self.assertContains(response, active.name)
        self.assertNotContains(response, blocked.name)
        self.assertNotContains(response, deleted.name)
        self.assertNotContains(response, "12000원")

    def test_detail_displays_name_price_image_and_description(self):
        product = self.create_product()
        response = self.client.get(reverse("products:detail", args=[product.public_id]))
        self.assertContains(response, product.name)
        self.assertContains(response, "35000원")
        self.assertContains(response, product.description)
        self.assertContains(response, product.image.url)
        self.assertTrue(product.image.url.startswith("/media/"))

    def test_blocked_and_deleted_details_are_not_public(self):
        blocked = self.create_product(status=Product.Status.BLOCKED)
        deleted = self.create_product(status=Product.Status.DELETED)
        self.assertEqual(
            self.client.get(reverse("products:detail", args=[blocked.public_id])).status_code, 404
        )
        self.assertEqual(
            self.client.get(reverse("products:detail", args=[deleted.public_id])).status_code, 404
        )

    def test_product_content_is_output_encoded(self):
        product = self.create_product(
            name="<script>alert(1)</script>",
            description='<img src=x onerror="alert(1)">',
        )
        response = self.client.get(reverse("products:detail", args=[product.public_id]))
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertNotContains(response, '<img src=x onerror="alert(1)">')
        self.assertContains(response, "&lt;script&gt;", html=False)


class ProductSearchTests(MediaTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()

    def test_searches_name_and_description_with_orm_parameters(self):
        by_name = self.create_product(name="빈티지 조명", description="거실 소품", price=30000)
        by_description = self.create_product(name="나무 선반", description="빈티지 수납", price=20000)
        self.create_product(name="게임 패드", description="전자기기", price=10000)
        response = self.client.get(reverse("products:search"), {"q": "빈티지"})
        self.assertContains(response, by_name.name)
        self.assertContains(response, by_description.name)
        self.assertNotContains(response, "게임 패드")
        injection = self.client.get(reverse("products:search"), {"q": "%' OR 1=1 --"})
        self.assertEqual(list(injection.context["products"]), [])

    def test_excludes_blocked_deleted_and_inactive_owner_products(self):
        self.create_product(name="공개 상품")
        self.create_product(name="차단 상품", status=Product.Status.BLOCKED)
        self.create_product(name="삭제 상품", status=Product.Status.DELETED)
        inactive = User.objects.create_user(
            username="inactive_search", email="inactive-search@example.com", password=TEST_PASSWORD
        )
        inactive.account_status = User.AccountStatus.SUSPENDED
        inactive.is_active = False
        inactive.save(update_fields=["account_status", "is_active"])
        self.create_product(owner=inactive, name="정지 사용자 상품")
        response = self.client.get(reverse("products:search"))
        self.assertContains(response, "공개 상품")
        self.assertNotContains(response, "차단 상품")
        self.assertNotContains(response, "삭제 상품")
        self.assertNotContains(response, "정지 사용자 상품")

    def test_price_sorting_and_input_validation(self):
        cheap = self.create_product(name="저가 상품", price=100)
        expensive = self.create_product(name="고가 상품", price=900)
        response = self.client.get(reverse("products:search"), {"sort": "price_asc"})
        products = list(response.context["products"])
        self.assertEqual([products[0], products[1]], [cheap, expensive])
        self.assertEqual(
            self.client.get(reverse("products:search"), {"q": "a" * 101}).status_code, 400
        )

    def test_output_is_escaped(self):
        self.create_product(name="<script>alert(1)</script>", description="safe")
        response = self.client.get(reverse("products:search"), {"q": "script"})
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;", html=False)

    @override_settings(SEARCH_RATE_LIMIT_PER_MINUTE=1)
    def test_search_rate_limit(self):
        self.assertEqual(self.client.get(reverse("products:search")).status_code, 200)
        self.assertEqual(self.client.get(reverse("products:search")).status_code, 429)


class ProductOwnershipTests(MediaTestCase):
    def setUp(self):
        super().setUp()
        self.other_user = User.objects.create_user(
            username="other_seller", email="other@example.com", password=TEST_PASSWORD
        )
        self.product = self.create_product()

    def test_my_products_only_shows_current_users_products(self):
        other_product = self.create_product(owner=self.other_user, name="다른 사람 상품")
        self.client.login(username="seller", password=TEST_PASSWORD)
        response = self.client.get(reverse("products:my_list"))
        self.assertContains(response, self.product.name)
        self.assertNotContains(response, other_product.name)

    def test_owner_can_update_product(self):
        self.client.login(username="seller", password=TEST_PASSWORD)
        response = self.client.post(
            reverse("products:update", args=[self.product.public_id]),
            {
                "name": "수정된 상품",
                "price": 44000,
                "description": "상품 설명을 안전하게 변경했습니다.",
            },
        )
        self.assertRedirects(
            response, reverse("products:detail", args=[self.product.public_id])
        )
        self.product.refresh_from_db()
        self.assertEqual(self.product.name, "수정된 상품")
        self.assertEqual(self.product.price, 44000)

    def test_other_user_cannot_update_or_delete_product(self):
        self.client.login(username="other_seller", password=TEST_PASSWORD)
        update_response = self.client.post(
            reverse("products:update", args=[self.product.public_id]),
            {"name": "탈취", "price": 0, "description": "권한 없음"},
        )
        delete_response = self.client.post(
            reverse("products:delete", args=[self.product.public_id])
        )
        self.assertEqual(update_response.status_code, 404)
        self.assertEqual(delete_response.status_code, 404)
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, Product.Status.ACTIVE)
        self.assertEqual(self.product.name, "원목 테이블")

    def test_replacing_image_removes_old_file_after_commit(self):
        old_image_name = self.product.image.name
        storage = self.product.image.storage
        self.client.login(username="seller", password=TEST_PASSWORD)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("products:update", args=[self.product.public_id]),
                {
                    "name": self.product.name,
                    "price": self.product.price,
                    "description": self.product.description,
                    "image": make_image(name="replacement.png", color=(232, 111, 58, 255)),
                },
            )
        self.assertEqual(response.status_code, 302)
        self.product.refresh_from_db()
        self.assertNotEqual(self.product.image.name, old_image_name)
        self.assertFalse(storage.exists(old_image_name))
        self.assertTrue(storage.exists(self.product.image.name))

    def test_owner_delete_is_soft_delete_and_removes_image(self):
        image_name = self.product.image.name
        storage = self.product.image.storage
        self.assertTrue(storage.exists(image_name))
        self.client.login(username="seller", password=TEST_PASSWORD)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("products:delete", args=[self.product.public_id]))
        self.assertRedirects(response, reverse("products:my_list"))
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, Product.Status.DELETED)
        self.assertFalse(self.product.image)
        self.assertFalse(storage.exists(image_name))

    def test_delete_requires_csrf_token(self):
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.user)
        response = csrf_client.post(reverse("products:delete", args=[self.product.public_id]))
        self.assertEqual(response.status_code, 403)
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, Product.Status.ACTIVE)
