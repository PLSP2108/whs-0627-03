import io
import uuid
import warnings

from django import forms
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from PIL import Image, ImageOps, UnidentifiedImageError

from .models import MAX_PRODUCT_PRICE, Product


MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
MAX_IMAGE_DIMENSION = 2048
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


class ProductSearchForm(forms.Form):
    SORT_CHOICES = (
        ("newest", "최신순"),
        ("price_asc", "낮은 가격순"),
        ("price_desc", "높은 가격순"),
    )
    q = forms.CharField(label="검색어", max_length=100, required=False)
    sort = forms.ChoiceField(label="정렬", choices=SORT_CHOICES, required=False)

    def clean_q(self):
        query = " ".join(self.cleaned_data["q"].split())
        if any(ord(char) < 32 for char in query):
            raise ValidationError("검색어에 사용할 수 없는 문자가 있습니다.")
        return query


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ("name", "price", "description", "image")
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "예: 원목 사이드 테이블"}),
            "price": forms.NumberInput(attrs={"min": 0, "max": MAX_PRODUCT_PRICE, "step": 1}),
            "description": forms.Textarea(
                attrs={"rows": 7, "placeholder": "상태, 사용 기간, 거래 시 참고할 내용을 적어 주세요."}
            ),
            "image": forms.FileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")
        if self.instance and self.instance.pk:
            self.fields["image"].required = False

    def clean_name(self):
        return " ".join(self.cleaned_data["name"].split())

    def clean_description(self):
        description = self.cleaned_data["description"].strip()
        if not description:
            raise ValidationError("상품 설명을 입력해 주세요.")
        return description

    def clean_image(self):
        uploaded = self.cleaned_data.get("image")
        if not uploaded or "image" not in self.files:
            return uploaded
        if uploaded.size > MAX_IMAGE_BYTES:
            raise ValidationError("상품 사진은 5MB 이하만 업로드할 수 있습니다.")

        try:
            uploaded.seek(0)
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                image = Image.open(uploaded)
                image.load()
            if image.format not in ALLOWED_IMAGE_FORMATS:
                raise ValidationError("JPEG, PNG, WebP 형식의 이미지만 사용할 수 있습니다.")

            image = ImageOps.exif_transpose(image)
            image.thumbnail((MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION), Image.Resampling.LANCZOS)
            output = io.BytesIO()
            has_alpha = image.mode in {"RGBA", "LA"} or (
                image.mode == "P" and "transparency" in image.info
            )
            if has_alpha:
                image.convert("RGBA").save(output, format="PNG", optimize=True)
                extension, content_type = "png", "image/png"
            else:
                image.convert("RGB").save(output, format="JPEG", quality=85, optimize=True)
                extension, content_type = "jpg", "image/jpeg"
        except ValidationError:
            raise
        except (Image.DecompressionBombError, Image.DecompressionBombWarning, UnidentifiedImageError, OSError, ValueError) as exc:
            raise ValidationError("손상되지 않은 JPEG, PNG, WebP 이미지를 업로드해 주세요.") from exc
        finally:
            uploaded.seek(0)

        if output.tell() > MAX_IMAGE_BYTES:
            raise ValidationError("재처리한 상품 사진은 5MB 이하만 저장할 수 있습니다.")

        return SimpleUploadedFile(
            f"sanitized-{uuid.uuid4().hex}.{extension}",
            output.getvalue(),
            content_type=content_type,
        )
