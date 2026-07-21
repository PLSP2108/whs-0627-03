from django.urls import path

from .views import (
    MyProductListView,
    ProductCreateView,
    ProductDeleteView,
    ProductDetailView,
    ProductListView,
    ProductUpdateView,
)


app_name = "products"

urlpatterns = [
    path("", ProductListView.as_view(), name="list"),
    path("new/", ProductCreateView.as_view(), name="create"),
    path("mine/", MyProductListView.as_view(), name="my_list"),
    path("<uuid:public_id>/", ProductDetailView.as_view(), name="detail"),
    path("<uuid:public_id>/edit/", ProductUpdateView.as_view(), name="update"),
    path("<uuid:public_id>/delete/", ProductDeleteView.as_view(), name="delete"),
]

