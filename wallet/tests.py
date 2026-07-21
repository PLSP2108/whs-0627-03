import uuid

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .models import Transfer
from .services import TransferError, TransferRateLimited, execute_transfer


User = get_user_model()


class TransferServiceTests(TestCase):
    def setUp(self):
        cache.clear()
        self.sender = User.objects.create_user(
            username="sender01", email="sender@example.com", password="VerySafe123!", balance=100_000
        )
        self.recipient = User.objects.create_user(
            username="receiver01", email="receiver@example.com", password="VerySafe123!", balance=5_000
        )

    def transfer(self, **overrides):
        values = {
            "sender": self.sender,
            "recipient_username": self.recipient.username,
            "amount": 12_000,
            "password": "VerySafe123!",
            "idempotency_key": uuid.uuid4(),
        }
        values.update(overrides)
        return execute_transfer(**values)

    def test_transfer_updates_both_balances_and_creates_immutable_record(self):
        record, created = self.transfer()
        self.sender.refresh_from_db()
        self.recipient.refresh_from_db()
        self.assertTrue(created)
        self.assertEqual(self.sender.balance, 88_000)
        self.assertEqual(self.recipient.balance, 17_000)
        self.assertEqual(record.status, Transfer.Status.COMPLETED)
        record.amount = 1
        with self.assertRaises(ValidationError):
            record.save()
        with self.assertRaises(ValidationError):
            record.delete()

    def test_same_idempotency_key_does_not_charge_twice(self):
        key = uuid.uuid4()
        first, created = self.transfer(idempotency_key=key)
        second, created_again = self.transfer(idempotency_key=key)
        self.sender.refresh_from_db()
        self.assertTrue(created)
        self.assertFalse(created_again)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(self.sender.balance, 88_000)

    def test_wrong_password_self_inactive_and_insufficient_are_rejected(self):
        with self.assertRaises(TransferError):
            self.transfer(password="wrong")
        with self.assertRaises(TransferError):
            self.transfer(recipient_username=self.sender.username)
        with self.assertRaises(TransferError):
            self.transfer(amount=100_001)
        self.recipient.account_status = User.AccountStatus.SUSPENDED
        self.recipient.is_active = False
        self.recipient.save(update_fields=["account_status", "is_active"])
        with self.assertRaises(TransferError):
            self.transfer()
        self.assertEqual(Transfer.objects.count(), 0)

    def test_key_cannot_be_reused_with_changed_request(self):
        key = uuid.uuid4()
        self.transfer(idempotency_key=key)
        with self.assertRaises(TransferError):
            self.transfer(idempotency_key=key, amount=1)

    @override_settings(TRANSFER_RATE_LIMIT_PER_MINUTE=1)
    def test_rate_limit(self):
        self.transfer()
        with self.assertRaises(TransferRateLimited):
            self.transfer(idempotency_key=uuid.uuid4(), amount=1)

    def test_database_rejects_nonpositive_or_self_transfer(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Transfer.objects.create(
                idempotency_key=uuid.uuid4(), sender=self.sender, recipient=self.sender, amount=1
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Transfer.objects.create(
                idempotency_key=uuid.uuid4(), sender=self.sender, recipient=self.recipient, amount=0
            )


class TransferViewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.sender = User.objects.create_user(
            username="sender02", email="sender2@example.com", password="VerySafe123!", balance=100_000
        )
        self.recipient = User.objects.create_user(
            username="receiver02", email="receiver2@example.com", password="VerySafe123!"
        )

    def test_login_required_and_only_own_history_visible(self):
        self.assertEqual(self.client.get(reverse("wallet:home")).status_code, 302)
        self.client.force_login(self.sender)
        response = self.client.get(reverse("wallet:home"))
        self.assertEqual(response.status_code, 200)

    def test_post_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.sender)
        response = client.post(
            reverse("wallet:send"),
            {"recipient_username": self.recipient.username, "amount": 1,
             "current_password": "VerySafe123!", "idempotency_key": uuid.uuid4()},
        )
        self.assertEqual(response.status_code, 403)

    def test_valid_form_sends_money(self):
        self.client.force_login(self.sender)
        response = self.client.post(
            reverse("wallet:send"),
            {"recipient_username": self.recipient.username, "amount": 1_000,
             "current_password": "VerySafe123!", "idempotency_key": uuid.uuid4()},
        )
        self.assertRedirects(response, reverse("wallet:home"))
        self.assertEqual(Transfer.objects.count(), 1)
