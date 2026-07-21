from django.contrib import admin

from .forms import ProductForm
from .models import Product


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    form = ProductForm
    list_display = ("name", "owner", "price", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("name", "owner__username")
    readonly_fields = ("public_id", "owner", "created_at", "updated_at")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
