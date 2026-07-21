from django.conf import settings
from django.core.validators import MinLengthValidator
from django.db import models
from django.db.models import Q

from products.models import Product


class Report(models.Model):
    class Status(models.TextChoices):
        RECEIVED = "received", "접수됨"
        AUTO_ACTIONED = "auto_actioned", "자동 조치됨"
        APPROVED = "approved", "승인됨"
        REJECTED = "rejected", "반려됨"

    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="submitted_reports",
    )
    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="received_reports",
        null=True,
        blank=True,
    )
    target_product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="reports",
        null=True,
        blank=True,
    )
    reason = models.TextField(max_length=1000, validators=[MinLengthValidator(10)])
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.RECEIVED,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(target_user__isnull=False, target_product__isnull=True)
                    | Q(target_user__isnull=True, target_product__isnull=False)
                ),
                name="moderation_exactly_one_target",
            ),
            models.UniqueConstraint(
                fields=["reporter", "target_user"],
                condition=Q(target_user__isnull=False),
                name="moderation_unique_user_report",
            ),
            models.UniqueConstraint(
                fields=["reporter", "target_product"],
                condition=Q(target_product__isnull=False),
                name="moderation_unique_product_report",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "-created_at"], name="moderation_report_status_idx")
        ]

    @property
    def target_label(self):
        if self.target_user_id:
            return f"사용자 {self.target_user.username}"
        return f"상품 {self.target_product.name}"


class ModerationEvent(models.Model):
    class Action(models.TextChoices):
        USER_DORMANT = "user_dormant", "사용자 휴면 전환"
        PRODUCT_BLOCKED = "product_blocked", "상품 차단"

    action = models.CharField(max_length=24, choices=Action.choices)
    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="moderation_events",
        null=True,
        blank=True,
    )
    target_product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="moderation_events",
        null=True,
        blank=True,
    )
    trigger_report = models.ForeignKey(Report, on_delete=models.PROTECT)
    unique_report_count = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(target_user__isnull=False, target_product__isnull=True)
                    | Q(target_user__isnull=True, target_product__isnull=False)
                ),
                name="moderation_event_exactly_one_target",
            )
        ]

