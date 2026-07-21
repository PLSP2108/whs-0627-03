import uuid
from pathlib import Path

from django.conf import settings
from django.core.validators import MaxValueValidator, MinLengthValidator, MinValueValidator
from django.db import models
from django.db.models import Q


MAX_PRODUCT_PRICE = 1_000_000_000


def product_image_upload_to(instance, filename):
    extension = Path(filename).suffix.lower()
    if extension not in {".jpg", ".jpeg", ".png", ".webp"}:
        extension = ".jpg"
    return f"product-images/{instance.owner.public_id}/{uuid.uuid4().hex}{extension}"


class Product(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "판매중"
        BLOCKED = "blocked", "차단됨"
        DELETED = "deleted", "삭제됨"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="products",
    )
    name = models.CharField("상품명", max_length=120, validators=[MinLengthValidator(2)])
    description = models.TextField("상품 설명", max_length=3000)
    price = models.PositiveBigIntegerField(
        "가격",
        validators=[MinValueValidator(0), MaxValueValidator(MAX_PRODUCT_PRICE)],
    )
    image = models.ImageField("상품 사진", upload_to=product_image_upload_to, max_length=500)
    status = models.CharField(
        "상태",
        max_length=16,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    created_at = models.DateTimeField("등록 시각", auto_now_add=True)
    updated_at = models.DateTimeField("수정 시각", auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(price__gte=0) & Q(price__lte=MAX_PRODUCT_PRICE),
                name="products_product_price_range",
            )
        ]
        indexes = [
            models.Index(fields=["status", "-created_at"], name="product_public_list_idx"),
            models.Index(fields=["owner", "status"], name="product_owner_status_idx"),
        ]

    def __str__(self):
        return self.name

