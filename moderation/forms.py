from django import forms

from .models import Report


class ReportForm(forms.ModelForm):
    class Meta:
        model = Report
        fields = ("reason",)
        labels = {"reason": "신고 사유"}
        widgets = {
            "reason": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 7,
                    "minlength": 10,
                    "maxlength": 1000,
                    "placeholder": "문제가 되는 행동이나 상품 내용을 10자 이상 구체적으로 작성해 주세요.",
                }
            )
        }

    def clean_reason(self):
        return self.cleaned_data["reason"].strip()

