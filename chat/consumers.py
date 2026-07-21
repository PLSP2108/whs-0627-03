from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.core.cache import cache
from django.db.models import Q

from .models import ChatMessage, Conversation
from .services import get_global_conversation


MESSAGE_LIMIT = 10
MESSAGE_WINDOW_SECONDS = 10


def allow_message(user_id):
    key = f"chat-rate:{user_id}"
    if cache.add(key, 1, timeout=MESSAGE_WINDOW_SECONDS):
        return True
    try:
        count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=MESSAGE_WINDOW_SECONDS)
        return True
    return count <= MESSAGE_LIMIT


class ChatConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        user = self.scope.get("user")
        if not user or not user.is_authenticated or not user.is_active:
            await self.close(code=4401)
            return

        room_kind = self.scope["url_route"]["kwargs"]["room_kind"]
        room_id = self.scope["url_route"]["kwargs"].get("room_id")
        self.room = await self.get_authorized_room(room_kind, room_id, user.pk)
        if not self.room:
            await self.close(code=4403)
            return

        self.group_name = f"chat_{self.room.public_id.hex}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def receive_json(self, content, **kwargs):
        raw_message = content.get("message") if isinstance(content, dict) else None
        if not isinstance(raw_message, str):
            await self.send_json(
                {"type": "error", "code": "invalid_message", "message": "메시지 형식이 올바르지 않습니다."}
            )
            return
        message = raw_message.strip()
        if not message or len(message) > 1000:
            await self.send_json(
                {"type": "error", "code": "invalid_message", "message": "메시지는 1~1000자로 입력해 주세요."}
            )
            return
        if not await database_sync_to_async(allow_message)(self.scope["user"].pk):
            await self.send_json(
                {"type": "error", "code": "rate_limited", "message": "메시지를 너무 빠르게 보내고 있습니다."}
            )
            return

        saved = await self.save_message(self.room.pk, self.scope["user"].pk, message)
        if not saved:
            await self.close(code=4403)
            return
        await self.channel_layer.group_send(
            self.group_name,
            {
                "type": "chat.message",
                "message": {
                    "id": saved["id"],
                    "sender": saved["sender"],
                    "content": saved["content"],
                    "created_at": saved["created_at"],
                },
            },
        )

    async def chat_message(self, event):
        if not await self.is_active_user(self.scope["user"].pk):
            await self.close(code=4403)
            return
        await self.send_json({"type": "message", **event["message"]})

    @database_sync_to_async
    def is_active_user(self, user_id):
        from accounts.models import User

        return User.objects.filter(pk=user_id, is_active=True).exists()

    @database_sync_to_async
    def get_authorized_room(self, room_kind, room_id, user_id):
        if room_kind == Conversation.Kind.GLOBAL:
            return get_global_conversation()
        return (
            Conversation.objects.filter(
                public_id=room_id,
                kind=Conversation.Kind.DIRECT,
            )
            .filter(Q(participant_one_id=user_id) | Q(participant_two_id=user_id))
            .first()
        )

    @database_sync_to_async
    def save_message(self, room_id, user_id, content):
        room = (
            Conversation.objects.select_related("participant_one", "participant_two")
            .filter(pk=room_id)
            .first()
        )
        if not room or (
            room.kind == Conversation.Kind.DIRECT
            and user_id not in {room.participant_one_id, room.participant_two_id}
        ):
            return None
        user = room.participant_one if room.participant_one_id == user_id else room.participant_two
        if room.kind == Conversation.Kind.GLOBAL:
            from accounts.models import User

            user = User.objects.filter(pk=user_id, is_active=True).first()
        if not user or not user.is_active:
            return None
        message = ChatMessage.objects.create(conversation=room, sender=user, content=content)
        return {
            "id": message.pk,
            "sender": user.username,
            "content": message.content,
            "created_at": message.created_at.isoformat(),
        }
