from django.urls import path

from .consumers import ChatConsumer


websocket_urlpatterns = [
    path("ws/chat/global/", ChatConsumer.as_asgi(), {"room_kind": "global"}),
    path("ws/chat/direct/<uuid:room_id>/", ChatConsumer.as_asgi(), {"room_kind": "direct"}),
]

