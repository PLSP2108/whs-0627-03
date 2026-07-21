from django.contrib import admin

from .models import ModerationEvent, Report


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("reporter", "target_label", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("reporter__username", "target_user__username", "target_product__name")
    readonly_fields = (
        "reporter",
        "target_user",
        "target_product",
        "reason",
        "status",
        "created_at",
        "updated_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ModerationEvent)
class ModerationEventAdmin(admin.ModelAdmin):
    list_display = ("action", "target_user", "target_product", "unique_report_count", "created_at")
    readonly_fields = (
        "action",
        "target_user",
        "target_product",
        "trigger_report",
        "unique_report_count",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

