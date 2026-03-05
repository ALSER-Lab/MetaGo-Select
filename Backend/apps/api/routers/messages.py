from typing import Optional, List
from datetime import datetime

from ninja import Router, Schema
from pydantic import ConfigDict
from django.http import HttpRequest

from apps.conversations.domain.services import ConversationService
from apps.messages.domain.services import MessageService
from apps.conversations.domain.exceptions import ConversationNotFoundError

router = Router(tags=["Messages"])


# ------------------------------------------------------------------
# Schemas
# ------------------------------------------------------------------

class MessageItem(Schema):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    sequence_number: int
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    created_at: Optional[datetime] = None

class MessagesPaginationData(Schema):
    messages: List[MessageItem]
    has_more: bool


class MessagesListOutput(Schema):
        success: bool
        data: Optional[MessagesPaginationData] = None
        error: Optional[dict] = None


# ------------------------------------------------------------------
# Endpoint
# ------------------------------------------------------------------

@router.get(
    "/{conversation_id}",
    response={
        200: MessagesListOutput,
        401: MessagesListOutput,
        404: MessagesListOutput,
    },
)
def list_messages(
    request: HttpRequest,
    conversation_id: int,
    limit: int = 30,
    offset: int = 0,
):

    limit = min(limit, 100)
    offset = max(offset, 0)

    if not request.user.is_authenticated:
        return 401, {
            "success": False,
            "data": None,
            "error": {
                "code": "UNAUTHORIZED",
                "message": "Authentication required",
            },
        }

    try:
        conversation = ConversationService.get_conversation(
            user=request.user,
            conversation_id=conversation_id,
        )

        messages = MessageService.get_conversation_messages_paginated(
            conversation=conversation,
            limit=limit,
            offset=offset,
        )

        messages["messages"].reverse()

        return 200, {
            "success": True,
            "data": messages,
            "error": None,
        }

    except ConversationNotFoundError:
        return 404, {
            "success": False,
            "data": None,
            "error": {
                "code": "NOT_FOUND",
                "message": "Conversation not found",
            },
        }