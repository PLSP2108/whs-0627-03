import uuid

from django.conf import settings
from django.core.validators import MinLengthValidator
from django.db import models
from django.db.models import F, Q


class Conversation(models.Model):
    class Kind(models.TextChoices):
        GLOBAL = "global", "전체 채팅"
        DIRECT = "direct", "1대1 채팅"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    kind = models.CharField(max_length=12, choices=Kind.choices)
    slug = models.CharField(max_length=32, unique=True, null=True, blank=True)
    participant_one = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="conversations_as_first",
        null=True,
        blank=True,
    )
    participant_two = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="conversations_as_second",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["participant_one", "participant_two"],
                condition=Q(kind="direct"),
                name="chat_unique_direct_participants",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        kind="global",
                        slug="global",
                        participant_one__isnull=True,
                        participant_two__isnull=True,
                    )
                    | Q(
                        kind="direct",
                        slug__isnull=True,
                        participant_one__isnull=False,
                        participant_two__isnull=False,
                        participant_one__lt=F("participant_two"),
                    )
                ),
                name="chat_valid_conversation_shape",
            ),
        ]

    def __str__(self):
        if self.kind == self.Kind.GLOBAL:
            return "전체 채팅"
        return f"{self.participant_one} ↔ {self.participant_two}"

    def has_participant(self, user):
        return self.kind == self.Kind.GLOBAL or user.pk in {
            self.participant_one_id,
            self.participant_two_id,
        }

    def other_participant(self, user):
        if self.kind != self.Kind.DIRECT:
            return None
        return self.participant_two if self.participant_one_id == user.pk else self.participant_one


class ChatMessage(models.Model):
    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.PROTECT,
        related_name="messages",
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="chat_messages",
    )
    content = models.CharField(max_length=1000, validators=[MinLengthValidator(1)])
    is_hidden = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(
                fields=["conversation", "is_hidden", "-created_at"],
                name="chat_recent_message_idx",
            )
        ]

    def __str__(self):
        return f"{self.sender}: {self.content[:40]}"

