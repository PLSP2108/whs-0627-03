from django import forms
from django.core.exceptions import ValidationError

from accounts.forms import SecureAuthenticationForm


class AdminAuthenticationForm(SecureAuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_staff:
            raise ValidationError("관리자 로그인 정보를 확인할 수 없습니다.", code="not_staff")


class AdminReauthenticationForm(forms.Form):
    password = forms.CharField(label="현재 비밀번호", widget=forms.PasswordInput)

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        self.fields["password"].widget.attrs["class"] = "form-control"

    def clean_password(self):
        password = self.cleaned_data["password"]
        if not self.user.check_password(password):
            raise ValidationError("비밀번호를 확인해 주세요.")
        return password
