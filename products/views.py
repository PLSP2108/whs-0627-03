from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from .forms import ProductForm
from .models import Product


class ProductListView(ListView):
    template_name = "products/product_list.html"
    context_object_name = "products"
    paginate_by = 30

    def get_queryset(self):
        return Product.objects.filter(status=Product.Status.ACTIVE, owner__is_active=True).only(
            "public_id", "name", "created_at"
        )


class ProductDetailView(DetailView):
    template_name = "products/product_detail.html"
    context_object_name = "product"
    slug_field = "public_id"
    slug_url_kwarg = "public_id"

    def get_queryset(self):
        return Product.objects.filter(
            status=Product.Status.ACTIVE, owner__is_active=True
        ).select_related("owner")


class ProductCreateView(LoginRequiredMixin, CreateView):
    model = Product
    form_class = ProductForm
    template_name = "products/product_form.html"

    def form_valid(self, form):
        form.instance.owner = self.request.user
        response = super().form_valid(form)
        messages.success(self.request, "상품을 등록했습니다.")
        return response

    def get_success_url(self):
        return reverse_lazy("products:detail", kwargs={"public_id": self.object.public_id})


class OwnerProductQuerysetMixin(LoginRequiredMixin):
    slug_field = "public_id"
    slug_url_kwarg = "public_id"

    def get_queryset(self):
        return Product.objects.filter(owner=self.request.user).exclude(status=Product.Status.DELETED)


class MyProductListView(LoginRequiredMixin, ListView):
    template_name = "products/my_product_list.html"
    context_object_name = "products"
    paginate_by = 20

    def get_queryset(self):
        return Product.objects.filter(owner=self.request.user).exclude(status=Product.Status.DELETED)


class ProductUpdateView(OwnerProductQuerysetMixin, UpdateView):
    model = Product
    form_class = ProductForm
    template_name = "products/product_form.html"

    def get_object(self, queryset=None):
        product = super().get_object(queryset)
        if not hasattr(self, "original_image_name"):
            self.original_image_name = product.image.name
            self.original_image_storage = product.image.storage
        return product

    def form_valid(self, form):
        response = super().form_valid(form)
        if (
            "image" in self.request.FILES
            and self.original_image_name != self.object.image.name
        ):
            transaction.on_commit(
                lambda: self.original_image_storage.delete(self.original_image_name),
                robust=True,
            )
        messages.success(self.request, "상품 정보를 수정했습니다.")
        return response

    def get_success_url(self):
        return reverse_lazy("products:detail", kwargs={"public_id": self.object.public_id})


class ProductDeleteView(OwnerProductQuerysetMixin, DetailView):
    model = Product
    template_name = "products/product_confirm_delete.html"
    context_object_name = "product"

    def post(self, request, *args, **kwargs):
        product = self.get_object()
        image_name = product.image.name
        storage = product.image.storage
        with transaction.atomic():
            product.status = Product.Status.DELETED
            product.image = ""
            product.save(update_fields=["status", "image", "updated_at"])
            if image_name:
                transaction.on_commit(lambda: storage.delete(image_name), robust=True)
        messages.success(request, "상품을 삭제했습니다.")
        return redirect("products:my_list")
