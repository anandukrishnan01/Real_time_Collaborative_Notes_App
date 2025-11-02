from channels.routing import ProtocolTypeRouter, URLRouter
from django.core.asgi import get_asgi_application
from notes.routing import websocket_urlpatterns
from accounts.middleware import JWTAuthMiddleware

application = ProtocolTypeRouter({
    "http": get_asgi_application(),
    "websocket": JWTAuthMiddleware(
        URLRouter(websocket_urlpatterns)
    ),
})
