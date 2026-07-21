from django.contrib.auth import views as auth_views
from django.urls import path

from .forms import SecureAuthenticationForm
from .views import AccountPasswordChangeView, my_page, profile, register


app_name = "accounts"

urlpatterns = [
    path("register/", register, name="register"),
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="accounts/login.html",
            authentication_form=SecureAuthenticationForm,
            redirect_authenticated_user=True,
        ),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("me/", my_page, name="my_page"),
    path("me/password/", AccountPasswordChangeView.as_view(), name="password_change"),
    path("users/<str:username>/", profile, name="profile"),
]

