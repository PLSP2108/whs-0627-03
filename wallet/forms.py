from django import forms
from django.core.exceptions import ValidationError


class TransferForm(forms.Form):
    recipient_username = forms.CharField(label="받는 사람 아이디", max_length=30)
    amount = forms.IntegerField(label="송금액", min_value=1, max_value=1_000_000_000)
    current_password = forms.CharField(label="현재 비밀번호", widget=forms.PasswordInput)
    idempotency_key = forms.UUIDField(widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name != "idempotency_key":
                field.widget.attrs.setdefault("class", "form-control")

    def clean_recipient_username(self):
        username = self.cleaned_data["recipient_username"].strip().lower()
        if not username:
            raise ValidationError("받는 사람을 입력해 주세요.")
        return username
