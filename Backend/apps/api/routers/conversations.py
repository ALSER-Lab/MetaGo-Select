from ninja import Router, Schema
from django.http import HttpRequest
from typing import Optional, List

from apps.conversations.domain.services import ConversationService
from apps.conversations.domain.exceptions import (
    ConversationNotFoundError,
    InvalidConversationTitleError,
)

router = Router(tags=["Conversations"])


# ------------------------------------------------------------------
# Schemas
# ------------------------------------------------------------------

class ConversationItem(Schema):
    id: int
    title: str
    created_at: Optional[str]
    updated_at: Optional[str]
    archived: bool


class StandardResponse(Schema):
    success: bool
    data: Optional[object] = None
    error: Optional[dict] = None


class ConversationCreateInput(Schema):
    title: str


class ConversationUpdateInput(Schema):
    title: Optional[str] = None
    archived: Optional[bool] = None


# ------------------------------------------------------------------
# List Conversations
# ------------------------------------------------------------------

@router.get(
    "/",
    response={200: StandardResponse}
)
def list_conversations(request: HttpRequest):

    conversations = ConversationService.get_user_conversations(
        user=request.user
    )

    data = [
        {
            "id": c.id,
            "title": c.title,
            "created_at": c.created_at,
            "updated_at": c.updated_at,
            "archived": c.archived,
        }
        for c in conversations
    ]

    return 200, {
        "success": True,
        "data": data,
        "error": None
    }


# ------------------------------------------------------------------
# Create Conversation
# ------------------------------------------------------------------

@router.post(
    "/",
    response={
        201: StandardResponse,
        400: StandardResponse,
    }
)
def create_conversation(request: HttpRequest, payload: ConversationCreateInput):

    try:
        conversation = ConversationService.create_conversation(
            user=request.user,
            title=payload.title,
        )

        return 201, {
            "success": True,
            "data": {
                "id": conversation.id,
                "title": conversation.title,
                "created_at": conversation.created_at,
                "updated_at": conversation.updated_at,
                "archived": conversation.archived,
            },
            "error": None
        }

    except InvalidConversationTitleError as e:
        return 400, {
            "success": False,
            "data": None,
            "error": {
                "code": "VALIDATION_ERROR",
                "message": str(e)
            }
        }


# ------------------------------------------------------------------
# Update Conversation
# ------------------------------------------------------------------

@router.patch(
    "/{conversation_id}",
    response={
        200: StandardResponse,
        400: StandardResponse,
        404: StandardResponse,
    }
)
def update_conversation(
    request: HttpRequest,
    conversation_id: int,
    payload: ConversationUpdateInput
):

    try:
        conversation = ConversationService.update_conversation(
            user=request.user,
            conversation_id=conversation_id,
            title=payload.title,
            archived=payload.archived,
        )

        return 200, {
            "success": True,
            "data": {
                "id": conversation.id,
                "title": conversation.title,
                "created_at": conversation.created_at,
                "updated_at": conversation.updated_at,
                "archived": conversation.archived,
            },
            "error": None
        }

    except InvalidConversationTitleError as e:
        return 400, {
            "success": False,
            "data": None,
            "error": {
                "code": "VALIDATION_ERROR",
                "message": str(e)
            }
        }

    except ConversationNotFoundError as e:
        return 404, {
            "success": False,
            "data": None,
            "error": {
                "code": "NOT_FOUND",
                "message": str(e)
            }
        }


# ------------------------------------------------------------------
# Delete (Archive)
# ------------------------------------------------------------------

@router.delete(
    "/{conversation_id}",
    response={
        200: StandardResponse,
        404: StandardResponse,
    }
)
def delete_conversation(request: HttpRequest, conversation_id: int):

    try:
        ConversationService.archive_conversation(
            user=request.user,
            conversation_id=conversation_id,
        )

        return 200, {
            "success": True,
            "data": None,
            "error": None
        }

    except ConversationNotFoundError as e:
        return 404, {
            "success": False,
            "data": None,
            "error": {
                "code": "NOT_FOUND",
                "message": str(e)
            }
        }