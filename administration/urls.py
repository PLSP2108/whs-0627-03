from django.urls import path
from . import views

app_name = "administration"
urlpatterns = [
    path("login/", views.AdminLoginView.as_view(), name="login"),
    path("reauthenticate/", views.reauthenticate, name="reauthenticate"),
    path("", views.dashboard, name="dashboard"),
    path("users/", views.user_list, name="users"),
    path("users/<int:user_id>/status/<str:status>/", views.user_status, name="user_status"),
    path("products/", views.product_list, name="products"),
    path("products/<int:product_id>/status/<str:status>/", views.product_status, name="product_status"),
    path("reports/", views.report_list, name="reports"),
    path("reports/<int:report_id>/status/<str:status>/", views.report_status, name="report_status"),
    path("messages/", views.message_list, name="messages"),
    path("messages/<int:message_id>/hidden/<int:hidden>/", views.message_visibility, name="message_visibility"),
    path("transfers/", views.transfer_list, name="transfers"),
]
