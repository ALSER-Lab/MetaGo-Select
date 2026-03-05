from ninja import Router, Schema
from django.http import HttpRequest
from typing import Optional

router = Router(tags=["Users"])


# ===================================
# Schemas
# ===================================

class UserProfile(Schema):
    id: int
    email: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    subscription_tier: str
    is_verified: bool


class StandardResponse(Schema):
    success: bool
    data: Optional[UserProfile] = None
    error: Optional[dict] = None


class UserUpdateInput(Schema):
    first_name: Optional[str] = None
    last_name: Optional[str] = None


# ===================================
# GET /users/me
# ===================================

@router.get(
    "/me",
    response={
        200: StandardResponse,
        401: StandardResponse,
    },
)
def get_user_me(request: HttpRequest):

    if not request.user.is_authenticated:
        return 401, {
            "success": False,
            "data": None,
            "error": {
                "code": "UNAUTHORIZED",
                "message": "Authentication required",
            },
        }

    user = request.user

    profile = {
        "id": user.id,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "subscription_tier": user.subscription_tier,
        "is_verified": user.is_verified,
    }

    return 200, {
        "success": True,
        "data": profile,
        "error": None,
    }


# ===================================
# PATCH /users/me
# ===================================

@router.patch(
    "/me",
    response={
        200: StandardResponse,
        401: StandardResponse,
    },
)
def update_user_me(request: HttpRequest, payload: UserUpdateInput):

    if not request.user.is_authenticated:
        return 401, {
            "success": False,
            "data": None,
            "error": {
                "code": "UNAUTHORIZED",
                "message": "Authentication required",
            },
        }

    user = request.user

    if payload.first_name is not None:
        user.first_name = payload.first_name

    if payload.last_name is not None:
        user.last_name = payload.last_name

    user.save(update_fields=["first_name", "last_name"])

    updated_profile = {
        "id": user.id,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "subscription_tier": user.subscription_tier,
        "is_verified": user.is_verified,
    }

    return 200, {
        "success": True,
        "data": updated_profile,
        "error": None,
    }