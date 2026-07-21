from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.conf import settings
from django.core.cache import cache
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse

from accounts.models import User
from config.asgi import application
from .models import ChatMessage
from .services import get_direct_conversation, get_global_conversation


TEST_PASSWORD = "Safe-chat-passphrase-63!"


def authenticated_headers(user):
    client = Client()
    client.force_login(user)
    session_id = client.cookies[settings.SESSION_COOKIE_NAME].value
    return [
        (b"host", b"testserver"),
        (b"origin", b"http://testserver"),
        (b"cookie", f"{settings.SESSION_COOKIE_NAME}={session_id}".encode()),
    ]


@override_settings(ALLOWED_HOSTS=["testserver"])
class ChatPageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="chat_user", email="chat@example.com", password=TEST_PASSWORD
        )
        self.other = User.objects.create_user(
            username="chat_friend", email="friend@example.com", password=TEST_PASSWORD
        )

    def test_chat_pages_require_login(self):
        for url in (reverse("chat:hub"), reverse("chat:global")):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)

    def test_global_and_direct_chat_pages_render_for_user(self):
        self.client.login(username="chat_user", password=TEST_PASSWORD)
        global_response = self.client.get(reverse("chat:global"))
        direct_response = self.client.get(reverse("chat:direct", args=[self.other.username]))
        self.assertContains(global_response, "전체 채팅")
        self.assertContains(direct_response, "chat_friend님과의 채팅")

    def test_user_cannot_start_chat_with_self_or_inactive_user(self):
        self.client.login(username="chat_user", password=TEST_PASSWORD)
        self.assertEqual(
            self.client.get(reverse("chat:direct", args=[self.user.username])).status_code, 404
        )
        self.other.is_active = False
        self.other.save()
        self.assertEqual(
            self.client.get(reverse("chat:direct", args=[self.other.username])).status_code, 404
        )

    def test_stored_message_is_output_encoded(self):
        room = get_global_conversation()
        ChatMessage.objects.create(
            conversation=room,
            sender=self.user,
            content='<img src=x onerror="alert(1)">',
        )
        self.client.login(username="chat_user", password=TEST_PASSWORD)
        response = self.client.get(reverse("chat:global"))
        self.assertNotContains(response, '<img src=x onerror="alert(1)">')
        self.assertContains(response, "&lt;img")


@override_settings(ALLOWED_HOSTS=["testserver"])
class ChatWebsocketTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="socket_user", email="socket@example.com", password=TEST_PASSWORD
        )
        self.other = User.objects.create_user(
            username="socket_friend", email="socket-friend@example.com", password=TEST_PASSWORD
        )
        self.outsider = User.objects.create_user(
            username="socket_outsider", email="outsider@example.com", password=TEST_PASSWORD
        )
        self.user_headers = authenticated_headers(self.user)
        self.other_headers = authenticated_headers(self.other)
        self.outsider_headers = authenticated_headers(self.outsider)
        self.direct_room = get_direct_conversation(self.user, self.other)

    async def test_anonymous_socket_is_rejected(self):
        communicator = WebsocketCommunicator(
            application,
            "/ws/chat/global/",
            headers=[(b"host", b"testserver"), (b"origin", b"http://testserver")],
        )
        connected, _ = await communicator.connect()
        self.assertFalse(connected)

    async def test_cross_site_websocket_origin_is_rejected(self):
        headers = [item for item in self.user_headers if item[0] != b"origin"]
        headers.append((b"origin", b"https://evil.example"))
        communicator = WebsocketCommunicator(application, "/ws/chat/global/", headers=headers)
        connected, _ = await communicator.connect()
        self.assertFalse(connected)

    async def test_global_message_is_persisted_and_broadcast(self):
        communicator = WebsocketCommunicator(
            application, "/ws/chat/global/", headers=self.user_headers
        )
        connected, _ = await communicator.connect()
        self.assertTrue(connected)
        await communicator.send_json_to({"message": " 전체 이웃에게 인사합니다. "})
        response = await communicator.receive_json_from()
        self.assertEqual(response["type"], "message")
        self.assertEqual(response["sender"], "socket_user")
        self.assertEqual(response["content"], "전체 이웃에게 인사합니다.")
        await communicator.disconnect()

        count = await database_sync_to_async(ChatMessage.objects.count)()
        self.assertEqual(count, 1)

    async def test_invalid_and_oversized_messages_are_rejected(self):
        communicator = WebsocketCommunicator(
            application, "/ws/chat/global/", headers=self.user_headers
        )
        connected, _ = await communicator.connect()
        self.assertTrue(connected)
        for value in ("   ", "x" * 1001, 123):
            await communicator.send_json_to({"message": value})
            response = await communicator.receive_json_from()
            self.assertEqual(response["type"], "error")
            self.assertEqual(response["code"], "invalid_message")
        await communicator.disconnect()
        self.assertEqual(await database_sync_to_async(ChatMessage.objects.count)(), 0)

    async def test_direct_room_allows_only_participants(self):
        path = f"/ws/chat/direct/{self.direct_room.public_id}/"
        first = WebsocketCommunicator(application, path, headers=self.user_headers)
        second = WebsocketCommunicator(application, path, headers=self.other_headers)
        outsider = WebsocketCommunicator(application, path, headers=self.outsider_headers)
        self.assertTrue((await first.connect())[0])
        self.assertTrue((await second.connect())[0])
        self.assertFalse((await outsider.connect())[0])

        await first.send_json_to({"message": "둘만 볼 수 있는 메시지"})
        first_response = await first.receive_json_from()
        second_response = await second.receive_json_from()
        self.assertEqual(first_response["content"], "둘만 볼 수 있는 메시지")
        self.assertEqual(second_response["content"], "둘만 볼 수 있는 메시지")
        await first.disconnect()
        await second.disconnect()

    async def test_message_rate_limit(self):
        communicator = WebsocketCommunicator(
            application, "/ws/chat/global/", headers=self.user_headers
        )
        self.assertTrue((await communicator.connect())[0])
        for index in range(10):
            await communicator.send_json_to({"message": f"메시지 {index}"})
            response = await communicator.receive_json_from()
            self.assertEqual(response["type"], "message")
        await communicator.send_json_to({"message": "제한 초과"})
        response = await communicator.receive_json_from()
        self.assertEqual(response["type"], "error")
        self.assertEqual(response["code"], "rate_limited")
        await communicator.disconnect()
