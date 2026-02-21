from ninja import NinjaAPI
from .auth import JWTAuth

api = NinjaAPI(auth=JWTAuth())

@api.get("/protected")
def protected(request):
    return {
        "message": "You are authenticated",
        "email": request.user.email
    }