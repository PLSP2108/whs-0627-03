import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from .forms import TransferForm
from .models import Transfer
from .services import TransferError, execute_transfer


@login_required
def wallet_home(request):
    transfers = Transfer.objects.filter(
        Q(sender=request.user) | Q(recipient=request.user)
    ).select_related("sender", "recipient")[:50]
    return render(request, "wallet/home.html", {"transfers": transfers})


@login_required
@require_http_methods(["GET", "POST"])
def send_money(request):
    initial = {"idempotency_key": uuid.uuid4()}
    form = TransferForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            transfer, created = execute_transfer(
                sender=request.user,
                recipient_username=form.cleaned_data["recipient_username"],
                amount=form.cleaned_data["amount"],
                password=form.cleaned_data["current_password"],
                idempotency_key=form.cleaned_data["idempotency_key"],
            )
        except TransferError as exc:
            form.add_error(None, str(exc))
        else:
            if created:
                messages.success(request, f"{transfer.recipient.username}님에게 {transfer.amount:,}원을 보냈습니다.")
            else:
                messages.info(request, "이미 완료된 송금 요청입니다.")
            return redirect("wallet:home")
    return render(request, "wallet/send.html", {"form": form})
