from django.core.exceptions import PermissionDenied
from django.db import transaction

from accounts.models import User
from chat.models import ChatMessage
from moderation.models import Report
from products.models import Product

from .models import AdminAuditLog


def _audit(actor, action, target, before, after):
    return AdminAuditLog.objects.create(
        actor=actor,
        action=action,
        target_type=target._meta.label_lower,
        target_id=str(target.pk),
        before_state=before,
        after_state=after,
    )


@transaction.atomic
def change_user_status(actor, user_id, status):
    if status not in User.AccountStatus.values:
        raise ValueError("invalid status")
    target = User.objects.select_for_update().get(pk=user_id)
    if target.pk == actor.pk:
        raise PermissionDenied("자신의 관리자 계정 상태는 변경할 수 없습니다.")
    before = {"account_status": target.account_status, "is_active": target.is_active}
    target.account_status = status
    target.is_active = status == User.AccountStatus.ACTIVE
    target.save(update_fields=["account_status", "is_active"])
    _audit(actor, "user.status.change", target, before, {
        "account_status": target.account_status, "is_active": target.is_active
    })
    return target


@transaction.atomic
def change_product_status(actor, product_id, status):
    if status not in {Product.Status.ACTIVE, Product.Status.BLOCKED}:
        raise ValueError("invalid status")
    target = Product.objects.select_for_update().get(pk=product_id)
    if target.status == Product.Status.DELETED:
        raise PermissionDenied("삭제된 상품은 복구할 수 없습니다.")
    before = {"status": target.status}
    target.status = status
    target.save(update_fields=["status", "updated_at"])
    _audit(actor, "product.status.change", target, before, {"status": target.status})
    return target


@transaction.atomic
def review_report(actor, report_id, status):
    if status not in {Report.Status.APPROVED, Report.Status.REJECTED}:
        raise ValueError("invalid status")
    report = Report.objects.select_for_update().select_related(
        "target_user", "target_product"
    ).get(pk=report_id)
    before = {"status": report.status}
    if report.target_product:
        before["target_product_status"] = report.target_product.status
    elif report.target_user:
        before["target_user_status"] = report.target_user.account_status
    report.status = status
    report.save(update_fields=["status", "updated_at"])
    if status == Report.Status.APPROVED:
        if report.target_product and report.target_product.status != Product.Status.DELETED:
            report.target_product.status = Product.Status.BLOCKED
            report.target_product.save(update_fields=["status", "updated_at"])
        elif report.target_user:
            report.target_user.account_status = User.AccountStatus.SUSPENDED
            report.target_user.is_active = False
            report.target_user.save(update_fields=["account_status", "is_active"])
    after = {"status": report.status}
    if report.target_product:
        after["target_product_status"] = report.target_product.status
    elif report.target_user:
        after["target_user_status"] = report.target_user.account_status
    _audit(actor, "report.review", report, before, after)
    return report


@transaction.atomic
def set_message_hidden(actor, message_id, hidden):
    message = ChatMessage.objects.select_for_update().get(pk=message_id)
    before = {"is_hidden": message.is_hidden}
    message.is_hidden = bool(hidden)
    message.save(update_fields=["is_hidden"])
    _audit(actor, "chat_message.visibility.change", message, before, {
        "is_hidden": message.is_hidden
    })
    return message
