import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q


class Transfer(models.Model):
    class Status(models.TextChoices):
        COMPLETED = "completed", "완료"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    idempotency_key = models.UUIDField(unique=True, editable=False)
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="sent_transfers"
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="received_transfers"
    )
    amount = models.PositiveBigIntegerField(validators=[MinValueValidator(1)])
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.COMPLETED)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name="wallet_transfer_positive_amount"),
            models.CheckConstraint(condition=~Q(sender=F("recipient")), name="wallet_transfer_distinct_users"),
        ]
        indexes = [
            models.Index(fields=["sender", "-created_at"], name="wallet_sender_history_idx"),
            models.Index(fields=["recipient", "-created_at"], name="wallet_recipient_history_idx"),
        ]

    def __str__(self):
        return f"{self.sender} -> {self.recipient}: {self.amount}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("완료된 송금 기록은 수정할 수 없습니다.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("완료된 송금 기록은 삭제할 수 없습니다.")
