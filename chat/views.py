from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import Http404
from django.views.generic import TemplateView

from accounts.models import User
from .services import (
    get_direct_conversation,
    get_global_conversation,
    get_recent_messages,
    get_user_conversations,
)


class ChatHubView(LoginRequiredMixin, TemplateView):
    template_name = "chat/hub.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["users"] = User.objects.filter(is_active=True).exclude(pk=self.request.user.pk).order_by(
            "username"
        )[:100]
        context["conversations"] = [
            {"room": room, "other": room.other_participant(self.request.user)}
            for room in get_user_conversations(self.request.user)[:50]
        ]
        return context


class GlobalChatView(LoginRequiredMixin, TemplateView):
    template_name = "chat/room.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        room = get_global_conversation()
        context.update(
            {
                "room": room,
                "room_title": "전체 채팅",
                "room_description": "Tiny Market의 모든 이웃과 대화할 수 있습니다.",
                "chat_messages": get_recent_messages(room),
                "websocket_path": "/ws/chat/global/",
                "other_user": None,
            }
        )
        return context


class DirectChatView(LoginRequiredMixin, TemplateView):
    template_name = "chat/room.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        other_user = User.objects.filter(
            username__iexact=self.kwargs["username"], is_active=True
        ).first()
        if not other_user or other_user.pk == self.request.user.pk:
            raise Http404
        room = get_direct_conversation(self.request.user, other_user)
        context.update(
            {
                "room": room,
                "room_title": f"{other_user.username}님과의 채팅",
                "room_description": "두 사용자만 볼 수 있는 1대1 대화입니다.",
                "chat_messages": get_recent_messages(room),
                "websocket_path": f"/ws/chat/direct/{room.public_id}/",
                "other_user": other_user,
            }
        )
        return context

