from django.db import IntegrityError
from django.db.models import Q

from .models import ChatMessage, Conversation


def get_global_conversation():
    try:
        conversation, _ = Conversation.objects.get_or_create(
            slug="global",
            defaults={"kind": Conversation.Kind.GLOBAL},
        )
        return conversation
    except IntegrityError:
        return Conversation.objects.get(slug="global")


def get_direct_conversation(user, other_user):
    if user.pk == other_user.pk or not user.is_active or not other_user.is_active:
        raise ValueError("유효한 상대 사용자가 필요합니다.")
    first, second = sorted((user, other_user), key=lambda item: item.pk)
    try:
        conversation, _ = Conversation.objects.get_or_create(
            kind=Conversation.Kind.DIRECT,
            participant_one=first,
            participant_two=second,
            defaults={"slug": None},
        )
        return conversation
    except IntegrityError:
        return Conversation.objects.get(
            kind=Conversation.Kind.DIRECT,
            participant_one=first,
            participant_two=second,
        )


def get_recent_messages(conversation, limit=50):
    messages = list(
        ChatMessage.objects.filter(conversation=conversation, is_hidden=False)
        .select_related("sender")
        .order_by("-created_at")[:limit]
    )
    messages.reverse()
    return messages


def get_user_conversations(user):
    return (
        Conversation.objects.filter(kind=Conversation.Kind.DIRECT)
        .filter(Q(participant_one=user) | Q(participant_two=user))
        .select_related("participant_one", "participant_two")
        .order_by("-created_at")
    )
