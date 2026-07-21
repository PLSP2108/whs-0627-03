import hashlib
import hmac
import ipaddress
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import LoginAttempt


MAX_LOGIN_FAILURES = 5
LOGIN_WINDOW = timedelta(minutes=15)
LOCKOUT_DURATION = timedelta(minutes=15)


def get_client_ip(request):
    remote_addr = request.META.get("REMOTE_ADDR", "")
    candidate = remote_addr
    if remote_addr in settings.TRUSTED_PROXY_IPS:
        candidate = request.META.get("HTTP_X_REAL_IP", remote_addr)
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return "unknown"


def login_attempt_key(request, username):
    identity = f"{username.strip().lower()}|{get_client_ip(request)}"
    return hmac.new(
        settings.SECRET_KEY.encode(), identity.encode(), hashlib.sha256
    ).hexdigest()


def is_login_blocked(key):
    attempt = LoginAttempt.objects.filter(pk=key).first()
    return bool(attempt and attempt.locked_until and attempt.locked_until > timezone.now())


@transaction.atomic
def record_login_failure(key):
    now = timezone.now()
    attempt, _ = LoginAttempt.objects.select_for_update().get_or_create(
        key=key,
        defaults={"window_started_at": now},
    )
    if now - attempt.window_started_at >= LOGIN_WINDOW:
        attempt.failures = 0
        attempt.window_started_at = now
        attempt.locked_until = None
    attempt.failures += 1
    if attempt.failures >= MAX_LOGIN_FAILURES:
        attempt.locked_until = now + LOCKOUT_DURATION
    attempt.save(update_fields=["failures", "window_started_at", "locked_until", "updated_at"])
    return attempt


def clear_login_failures(key):
    LoginAttempt.objects.filter(pk=key).delete()
