from functools import wraps
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied
from django.http import HttpResponseBadRequest
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.models import User
from chat.models import ChatMessage
from moderation.models import Report
from products.models import Product
from wallet.models import Transfer

from .forms import AdminAuthenticationForm, AdminReauthenticationForm
from .models import AdminAuditLog
from .services import change_product_status, change_user_status, review_report, set_message_hidden


ADMIN_AUTH_SESSION_KEY = "admin_authenticated_at"


class AdminLoginView(LoginView):
    authentication_form = AdminAuthenticationForm
    template_name = "administration/login.html"
    redirect_authenticated_user = False

    def form_valid(self, form):
        response = super().form_valid(form)
        self.request.session[ADMIN_AUTH_SESSION_KEY] = timezone.now().timestamp()
        return response

    def get_success_url(self):
        return reverse("administration:dashboard")


def admin_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"{reverse('administration:login')}?next={request.get_full_path()}")
        if not request.user.is_active or not request.user.is_staff:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapped


def recent_admin_auth(request):
    authenticated_at = request.session.get(ADMIN_AUTH_SESSION_KEY, 0)
    return timezone.now().timestamp() - authenticated_at <= settings.ADMIN_REAUTH_MAX_AGE_SECONDS


def _page(request, queryset):
    return Paginator(queryset, 25).get_page(request.GET.get("page"))


@admin_required
def dashboard(request):
    return render(request, "administration/dashboard.html", {
        "counts": {"users": User.objects.count(), "products": Product.objects.count(),
                   "reports": Report.objects.count(), "messages": ChatMessage.objects.count(),
                   "transfers": Transfer.objects.count()},
        "audit_logs": AdminAuditLog.objects.select_related("actor")[:10],
    })


@admin_required
def reauthenticate(request):
    next_url = request.GET.get("next") or request.POST.get("next") or reverse("administration:dashboard")
    form = AdminReauthenticationForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        request.session[ADMIN_AUTH_SESSION_KEY] = timezone.now().timestamp()
        if not url_has_allowed_host_and_scheme(next_url, {request.get_host()}, require_https=request.is_secure()):
            next_url = reverse("administration:dashboard")
        messages.success(request, "관리자 재인증이 완료되었습니다. 관리 작업을 다시 실행해 주세요.")
        return redirect(next_url)
    return render(request, "administration/reauthenticate.html", {"form": form, "next": next_url})


@admin_required
def user_list(request):
    users = User.objects.order_by("-date_joined")
    q, status = request.GET.get("q", "")[:100], request.GET.get("status", "")
    if q: users = users.filter(Q(username__icontains=q) | Q(email__icontains=q))
    if status in User.AccountStatus.values: users = users.filter(account_status=status)
    return render(request, "administration/users.html", {"page_obj": _page(request, users), "statuses": User.AccountStatus.choices})


@admin_required
def product_list(request):
    products = Product.objects.select_related("owner").order_by("-created_at")
    q, status = request.GET.get("q", "")[:100], request.GET.get("status", "")
    if q: products = products.filter(Q(name__icontains=q) | Q(owner__username__icontains=q))
    if status in Product.Status.values: products = products.filter(status=status)
    return render(request, "administration/products.html", {"page_obj": _page(request, products)})


@admin_required
def report_list(request):
    reports = Report.objects.select_related("reporter", "target_user", "target_product")
    status = request.GET.get("status", "")
    if status in Report.Status.values: reports = reports.filter(status=status)
    return render(request, "administration/reports.html", {
        "page_obj": _page(request, reports),
        "review_statuses": ((Report.Status.APPROVED, "승인"), (Report.Status.REJECTED, "반려")),
    })


@admin_required
def message_list(request):
    messages_qs = ChatMessage.objects.select_related("sender", "conversation").order_by("-created_at")
    q = request.GET.get("q", "")[:100]
    if q: messages_qs = messages_qs.filter(Q(content__icontains=q) | Q(sender__username__icontains=q))
    return render(request, "administration/messages.html", {"page_obj": _page(request, messages_qs)})


@admin_required
def transfer_list(request):
    transfers = Transfer.objects.select_related("sender", "recipient").order_by("-created_at")
    q = request.GET.get("q", "")[:100]
    if q: transfers = transfers.filter(Q(sender__username__icontains=q) | Q(recipient__username__icontains=q))
    return render(request, "administration/transfers.html", {"page_obj": _page(request, transfers)})


def sensitive_action(service, success_message, return_view_name):
    def decorator(view):
        @admin_required
        @require_POST
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            return_url = reverse(return_view_name)
            if not recent_admin_auth(request):
                query = urlencode({"next": return_url})
                return redirect(f"{reverse('administration:reauthenticate')}?{query}")
            try:
                service(request.user, *args, **kwargs)
            except (ObjectDoesNotExist, ValueError):
                return HttpResponseBadRequest("관리 요청 정보를 확인할 수 없습니다.")
            messages.success(request, success_message)
            return redirect(return_url)
        return wrapped
    return decorator


@sensitive_action(change_user_status, "사용자 상태를 변경했습니다.", "administration:users")
def user_status(request, user_id, status): pass

@sensitive_action(change_product_status, "상품 상태를 변경했습니다.", "administration:products")
def product_status(request, product_id, status): pass

@sensitive_action(review_report, "신고 검토 결과를 저장했습니다.", "administration:reports")
def report_status(request, report_id, status): pass

@sensitive_action(set_message_hidden, "채팅 메시지 공개 상태를 변경했습니다.", "administration:messages")
def message_visibility(request, message_id, hidden): pass
