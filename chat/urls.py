from django.urls import path

from .views import ChatHubView, DirectChatView, GlobalChatView


app_name = "chat"

urlpatterns = [
    path("", ChatHubView.as_view(), name="hub"),
    path("global/", GlobalChatView.as_view(), name="global"),
    path("direct/<str:username>/", DirectChatView.as_view(), name="direct"),
]

