from ninja import NinjaAPI
from .auth import JWTAuth
from .routers.chat import router as chat_router
from .routers.health import router as health_router
from .routers.conversations import router as conversations_router
from .routers.messages import router as messages_router
from .routers.users import router as users_router
from .routers.genomic_search import router as genomic_search_router
api = NinjaAPI(auth=JWTAuth())
api.add_router("/v1/chat", chat_router)
api.add_router("/v1/conversations", conversations_router)
api.add_router("/v1/messages", messages_router)
api.add_router("/v1/users", users_router)
api.add_router("/v1/health", health_router)
api.add_router("/v1/genomic-search", genomic_search_router)
