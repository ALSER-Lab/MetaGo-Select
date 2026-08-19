from ninja import NinjaAPI
from .auth import JWTAuth
from .routers.chat import router as chat_router
from .routers.health import router as health_router
from .routers.conversations import router as conversations_router
from .routers.messages import router as messages_router
from .routers.users import router as users_router
from .routers.metadata import router as metadata_router
from .routers.datasets import router as datasets_router
api = NinjaAPI(auth=JWTAuth())
api.add_router("/v1/chat", chat_router)
api.add_router("/v1/conversations", conversations_router)
api.add_router("/v1/messages", messages_router)
api.add_router("/v1/users", users_router)
api.add_router("/v1/health", health_router)
api.add_router("/v1/metadata", metadata_router)
api.add_router("/v1/datasets", datasets_router)
