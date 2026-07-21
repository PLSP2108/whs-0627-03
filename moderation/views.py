from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import Http404
from django.urls import reverse_lazy
from django.views.generic import FormView, ListView

from accounts.models import User
from products.models import Product
from .forms import ReportForm
from .models import Report
from .services import (
    AlreadyReported,
    InvalidReportTarget,
    ReportRateLimited,
    submit_product_report,
    submit_user_report,
)


class BaseReportView(LoginRequiredMixin, FormView):
    form_class = ReportForm
    template_name = "moderation/report_form.html"
    success_url = reverse_lazy("moderation:my_reports")

    def handle_report_error(self, form, exc):
        form.add_error(None, str(exc))
        return self.form_invalid(form)


class UserReportView(BaseReportView):
    def get_target(self):
        target = User.objects.filter(
            username__iexact=self.kwargs["username"], is_active=True
        ).first()
        if not target or target.pk == self.request.user.pk:
            raise Http404
        return target

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({"target_type": "사용자", "target": self.get_target()})
        return context

    def form_valid(self, form):
        try:
            submit_user_report(self.request.user, self.get_target(), form.cleaned_data["reason"])
        except (AlreadyReported, InvalidReportTarget, ReportRateLimited) as exc:
            return self.handle_report_error(form, exc)
        messages.success(self.request, "사용자 신고를 접수했습니다.")
        return super().form_valid(form)


class ProductReportView(BaseReportView):
    def get_target(self):
        target = (
            Product.objects.filter(
                public_id=self.kwargs["public_id"],
                status=Product.Status.ACTIVE,
                owner__is_active=True,
            )
            .select_related("owner")
            .first()
        )
        if not target or target.owner_id == self.request.user.pk:
            raise Http404
        return target

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({"target_type": "상품", "target": self.get_target()})
        return context

    def form_valid(self, form):
        try:
            submit_product_report(self.request.user, self.get_target(), form.cleaned_data["reason"])
        except (AlreadyReported, InvalidReportTarget, ReportRateLimited) as exc:
            return self.handle_report_error(form, exc)
        messages.success(self.request, "상품 신고를 접수했습니다.")
        return super().form_valid(form)


class MyReportListView(LoginRequiredMixin, ListView):
    template_name = "moderation/my_reports.html"
    context_object_name = "reports"
    paginate_by = 30

    def get_queryset(self):
        return Report.objects.filter(reporter=self.request.user).select_related(
            "target_user", "target_product"
        )

