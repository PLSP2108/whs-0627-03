from django.urls import path

from .views import MyReportListView, ProductReportView, UserReportView


app_name = "moderation"

urlpatterns = [
    path("mine/", MyReportListView.as_view(), name="my_reports"),
    path("users/<str:username>/", UserReportView.as_view(), name="report_user"),
    path("products/<uuid:public_id>/", ProductReportView.as_view(), name="report_product"),
]

