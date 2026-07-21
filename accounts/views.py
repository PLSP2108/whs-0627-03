from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import PasswordChangeView
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_http_methods

from .forms import ProfileForm, RegistrationForm, StyledPasswordChangeForm
from .models import User


def health_check(request):
    return JsonResponse({"status": "ok"})


@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("accounts:my_page")
    form = RegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "회원가입이 완료되었습니다. 로그인해 주세요.")
        return redirect("accounts:login")
    return render(request, "accounts/register.html", {"form": form})


def profile(request, username):
    profile_user = get_object_or_404(User, username__iexact=username, is_active=True)
    return render(request, "accounts/profile.html", {"profile_user": profile_user})


@login_required
@require_http_methods(["GET", "POST"])
def my_page(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "자기소개를 저장했습니다.")
        return redirect("accounts:my_page")
    return render(request, "accounts/my_page.html", {"form": form})


class AccountPasswordChangeView(LoginRequiredMixin, PasswordChangeView):
    form_class = StyledPasswordChangeForm
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:my_page")

    def form_valid(self, form):
        messages.success(self.request, "비밀번호를 안전하게 변경했습니다.")
        return super().form_valid(form)


def csrf_failure(request, reason=""):
    return render(request, "errors/403_csrf.html", status=403)

