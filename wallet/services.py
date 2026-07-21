from django.conf import settings
from django.core.cache import cache
from django.db import IntegrityError, transaction

from accounts.models import User
from .models import Transfer


class TransferError(Exception):
    pass


class TransferRateLimited(TransferError):
    pass


def consume_transfer_quota(user_id):
    key = f"transfer-rate:{user_id}"
    if cache.add(key, 1, timeout=60):
        return True
    try:
        return cache.incr(key) <= settings.TRANSFER_RATE_LIMIT_PER_MINUTE
    except ValueError:
        cache.set(key, 1, timeout=60)
        return True


@transaction.atomic
def execute_transfer(*, sender, recipient_username, amount, password, idempotency_key):
    if not sender.check_password(password):
        raise TransferError("송금 정보를 확인할 수 없습니다.")
    if amount <= 0:
        raise TransferError("송금 정보를 확인할 수 없습니다.")
    if not consume_transfer_quota(sender.pk):
        raise TransferRateLimited("요청이 너무 많습니다. 잠시 후 다시 시도해 주세요.")

    existing = Transfer.objects.select_related("recipient").filter(
        idempotency_key=idempotency_key
    ).first()
    if existing:
        if (
            existing.sender_id == sender.pk
            and existing.recipient.username == recipient_username
            and existing.amount == amount
        ):
            return existing, False
        raise TransferError("송금 정보를 확인할 수 없습니다.")

    recipient_id = User.objects.filter(
        username__iexact=recipient_username, is_active=True
    ).values_list("pk", flat=True).first()
    if not recipient_id or recipient_id == sender.pk:
        raise TransferError("송금 정보를 확인할 수 없습니다.")

    locked = {
        user.pk: user
        for user in User.objects.select_for_update().filter(
            pk__in=sorted([sender.pk, recipient_id]), is_active=True
        )
    }
    locked_sender = locked.get(sender.pk)
    recipient = locked.get(recipient_id)
    if not locked_sender or not recipient or locked_sender.balance < amount:
        raise TransferError("잔액 또는 송금 정보를 확인해 주세요.")

    locked_sender.balance -= amount
    recipient.balance += amount
    locked_sender.save(update_fields=["balance"])
    recipient.save(update_fields=["balance"])
    try:
        transfer = Transfer.objects.create(
            idempotency_key=idempotency_key,
            sender=locked_sender,
            recipient=recipient,
            amount=amount,
        )
    except IntegrityError as exc:
        raise TransferError("이미 처리된 요청입니다.") from exc
    return transfer, True
