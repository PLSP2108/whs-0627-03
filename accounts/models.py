import uuid

from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models
from django.db.models.functions import Lower


username_validator = RegexValidator(
    regex=r"^[a-z0-9_]{4,30}$",
    message="아이디는 4~30자의 영문 소문자, 숫자, 밑줄만 사용할 수 있습니다.",
)


class User(AbstractUser):
    class AccountStatus(models.TextChoices):
        ACTIVE = "active", "활성"
        DORMANT = "dormant", "휴면"
        SUSPENDED = "suspended", "정지"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    username = models.CharField(
        "아이디",
        max_length=30,
        unique=True,
        validators=[username_validator],
        help_text="4~30자의 영문 소문자, 숫자, 밑줄을 사용하세요.",
    )
    email = models.EmailField("이메일", unique=True)
    introduction = models.CharField("자기소개", max_length=500, blank=True)
    balance = models.PositiveBigIntegerField("가상 잔액", default=100_000)
    account_status = models.CharField(
        "계정 상태", max_length=16, choices=AccountStatus.choices, default=AccountStatus.ACTIVE
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("username"), name="accounts_user_username_ci_unique"),
            models.UniqueConstraint(Lower("email"), name="accounts_user_email_ci_unique"),
            models.CheckConstraint(condition=models.Q(balance__gte=0), name="accounts_user_balance_nonnegative"),
        ]

    def save(self, *args, **kwargs):
        self.username = self.username.strip().lower()
        self.email = self.email.strip().lower()
        self.introduction = self.introduction.strip()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.username


class LoginAttempt(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    failures = models.PositiveSmallIntegerField(default=0)
    window_started_at = models.DateTimeField()
    locked_until = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["updated_at"], name="login_attempt_updated_idx")]
