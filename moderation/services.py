from django.conf import settings
from django.core.cache import cache
from django.db import IntegrityError, transaction

from accounts.models import User
from products.models import Product
from .models import ModerationEvent, Report


class ReportError(Exception):
    pass


class AlreadyReported(ReportError):
    pass


class InvalidReportTarget(ReportError):
    pass


class ReportRateLimited(ReportError):
    pass


def consume_report_quota(user_id):
    key = f"report-rate:{user_id}"
    limit = settings.REPORT_RATE_LIMIT_PER_HOUR
    if cache.add(key, 1, timeout=3600):
        return True
    try:
        count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=3600)
        return True
    return count <= limit


@transaction.atomic
def submit_user_report(reporter, target_user, reason):
    if reporter.pk == target_user.pk:
        raise InvalidReportTarget("자기 자신은 신고할 수 없습니다.")
    if not consume_report_quota(reporter.pk):
        raise ReportRateLimited("신고 요청이 너무 많습니다. 잠시 후 다시 시도해 주세요.")
    locked_target = User.objects.select_for_update().filter(
        pk=target_user.pk, is_active=True
    ).first()
    if not locked_target:
        raise InvalidReportTarget("신고할 수 없는 사용자입니다.")
    try:
        report = Report.objects.create(
            reporter=reporter,
            target_user=locked_target,
            reason=reason,
        )
    except IntegrityError as exc:
        raise AlreadyReported("이미 신고한 사용자입니다.") from exc

    count = Report.objects.filter(target_user=locked_target).count()
    action_taken = False
    if count >= settings.REPORT_BLOCK_THRESHOLD and locked_target.is_active:
        locked_target.account_status = User.AccountStatus.DORMANT
        locked_target.is_active = False
        locked_target.save(update_fields=["account_status", "is_active"])
        Report.objects.filter(target_user=locked_target).update(status=Report.Status.AUTO_ACTIONED)
        ModerationEvent.objects.create(
            action=ModerationEvent.Action.USER_DORMANT,
            target_user=locked_target,
            trigger_report=report,
            unique_report_count=count,
        )
        action_taken = True
    return report, action_taken


@transaction.atomic
def submit_product_report(reporter, target_product, reason):
    if reporter.pk == target_product.owner_id:
        raise InvalidReportTarget("자신의 상품은 신고할 수 없습니다.")
    if not consume_report_quota(reporter.pk):
        raise ReportRateLimited("신고 요청이 너무 많습니다. 잠시 후 다시 시도해 주세요.")
    locked_target = (
        Product.objects.select_for_update()
        .select_related("owner")
        .filter(
            pk=target_product.pk,
            status=Product.Status.ACTIVE,
            owner__is_active=True,
        )
        .first()
    )
    if not locked_target:
        raise InvalidReportTarget("신고할 수 없는 상품입니다.")
    try:
        report = Report.objects.create(
            reporter=reporter,
            target_product=locked_target,
            reason=reason,
        )
    except IntegrityError as exc:
        raise AlreadyReported("이미 신고한 상품입니다.") from exc

    count = Report.objects.filter(target_product=locked_target).count()
    action_taken = False
    if count >= settings.REPORT_BLOCK_THRESHOLD and locked_target.status == Product.Status.ACTIVE:
        locked_target.status = Product.Status.BLOCKED
        locked_target.save(update_fields=["status", "updated_at"])
        Report.objects.filter(target_product=locked_target).update(
            status=Report.Status.AUTO_ACTIONED
        )
        ModerationEvent.objects.create(
            action=ModerationEvent.Action.PRODUCT_BLOCKED,
            target_product=locked_target,
            trigger_report=report,
            unique_report_count=count,
        )
        action_taken = True
    return report, action_taken
