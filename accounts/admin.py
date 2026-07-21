from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import LoginAttempt, User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("프로필", {"fields": ("public_id", "introduction")}),)
    readonly_fields = ("public_id", "last_login", "date_joined")
    list_display = ("username", "email", "is_active", "is_staff", "date_joined")
    search_fields = ("username", "email")


@admin.register(LoginAttempt)
class LoginAttemptAdmin(admin.ModelAdmin):
    list_display = ("key", "failures", "locked_until", "updated_at")
    readonly_fields = ("key", "failures", "window_started_at", "locked_until", "updated_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

