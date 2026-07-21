from django.contrib import admin

from .models import ChatMessage, Conversation


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("public_id", "kind", "participant_one", "participant_two", "created_at")
    list_filter = ("kind",)
    readonly_fields = ("public_id", "kind", "slug", "participant_one", "participant_two", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ("sender", "conversation", "is_hidden", "created_at")
    list_filter = ("is_hidden", "created_at")
    search_fields = ("sender__username", "content")
    readonly_fields = ("conversation", "sender", "content", "created_at")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

