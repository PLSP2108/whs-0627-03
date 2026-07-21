import logging

from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, UserCreationForm
from django.core.exceptions import ValidationError

from .models import User
from .security import clear_login_failures, is_login_blocked, login_attempt_key, record_login_failure


security_logger = logging.getLogger("accounts.security")


class StyledFormMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")


class RegistrationForm(StyledFormMixin, UserCreationForm):
    email = forms.EmailField(label="이메일", max_length=254)
    introduction = forms.CharField(
        label="자기소개",
        max_length=500,
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
    )

    class Meta:
        model = User
        fields = ("username", "email", "introduction", "password1", "password2")

    def clean_username(self):
        username = self.cleaned_data["username"].strip().lower()
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError("이미 사용 중인 아이디입니다.")
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("이미 사용 중인 이메일입니다.")
        return email


class SecureAuthenticationForm(StyledFormMixin, AuthenticationForm):
    error_messages = {
        "invalid_login": "아이디 또는 비밀번호가 올바르지 않습니다.",
        "inactive": "아이디 또는 비밀번호가 올바르지 않습니다.",
    }

    def clean(self):
        username = self.data.get("username", "")
        key = login_attempt_key(self.request, username)
        if is_login_blocked(key):
            security_logger.warning("Blocked login attempt key=%s", key[:12])
            raise ValidationError(
                "로그인 시도가 너무 많습니다. 잠시 후 다시 시도해 주세요.",
                code="login_locked",
            )
        try:
            cleaned_data = super().clean()
        except ValidationError as exc:
            attempt = record_login_failure(key)
            security_logger.info("Failed login attempt key=%s failures=%s", key[:12], attempt.failures)
            if attempt.locked_until:
                raise ValidationError(
                    "로그인 시도가 너무 많습니다. 잠시 후 다시 시도해 주세요.",
                    code="login_locked",
                ) from exc
            raise
        clear_login_failures(key)
        return cleaned_data


class ProfileForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ("introduction",)
        widgets = {"introduction": forms.Textarea(attrs={"rows": 5})}

    def clean_introduction(self):
        return self.cleaned_data["introduction"].strip()


class StyledPasswordChangeForm(StyledFormMixin, PasswordChangeForm):
    pass

