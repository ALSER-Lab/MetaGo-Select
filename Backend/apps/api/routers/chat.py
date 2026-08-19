from ninja import Router, Schema
from typing import Optional
import json

from django.http import HttpRequest, StreamingHttpResponse

from apps.messages.domain.services import ChatService
from apps.metadata_filter.domain.services import MetadataChatService
from apps.metadata_filter.domain.generic import GenericDatasetChatService
from apps.metadata_filter.models import FilterSession
from apps.conversations.domain.exceptions import ConversationNotFoundError
from apps.messages.domain.exceptions import (
    InvalidMessageContentError,
    LLMConfigurationError,
    LLMProviderError,
)

router = Router(tags=["Chat"])


# ------------------------------------------------------------------
# Schemas
# ------------------------------------------------------------------

class ChatSendInput(Schema):
    conversation_id: int
    message: str


class ChatSendOutput(Schema):
    success: bool
    data: Optional[dict] = None
    error: Optional[dict] = None


# ------------------------------------------------------------------
# Endpoint
# ------------------------------------------------------------------

@router.post(
    "/send",
    response={
        200: ChatSendOutput,
        400: ChatSendOutput,
        401: ChatSendOutput,
        404: ChatSendOutput,
        502: ChatSendOutput,
        503: ChatSendOutput,
    },
)
def send_message(request: HttpRequest, payload: ChatSendInput):

    # ------------------------------------------------------------------
    # Authentication Check
    # ------------------------------------------------------------------

    if not request.user.is_authenticated:
        return 401, {
            "success": False,
            "data": None,
            "error": {
                "code": "UNAUTHORIZED",
                "message": "Authentication required"
            }
        }

    # ------------------------------------------------------------------
    # Business Logic
    # ------------------------------------------------------------------

    try:
        result = ChatService.send_message(
            user=request.user,
            conversation_id=payload.conversation_id,
            content=payload.message,
        )

        return 200, {
            "success": True,
            "data": {
                "conversation_id": result["conversation"].id,
                "user_message": {
                    "id": result["user_message"].id,
                    "content": result["user_message"].content,
                    "sequence_number": result["user_message"].sequence_number,
                },
                "assistant_message": {
                    "id": result["assistant_message"].id,
                    "content": result["assistant_message"].content,
                    "sequence_number": result["assistant_message"].sequence_number,
                },
            },
            "error": None,
        }

    # ------------------------------------------------------------------
    # Error Handling
    # ------------------------------------------------------------------

    except ConversationNotFoundError:
        return 404, {
            "success": False,
            "data": None,
            "error": {
                "code": "NOT_FOUND",
                "message": "Conversation not found"
            }
        }

    except InvalidMessageContentError:
        return 400, {
            "success": False,
            "data": None,
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Message content cannot be empty"
            }
        }

    except LLMConfigurationError as exc:
        return 503, {
            "success": False,
            "data": None,
            "error": {"code": "NOT_CONFIGURED", "message": str(exc)},
        }

    except LLMProviderError as exc:
        return 502, {
            "success": False,
            "data": None,
            "error": {"code": "PROVIDER_ERROR", "message": str(exc)},
        }


@router.post("/stream")
def stream_message(request: HttpRequest, payload: ChatSendInput):
    """Stream newline-delimited JSON events for a chat response."""

    def events():
        try:
            session = FilterSession.objects.filter(conversation_id=payload.conversation_id).first()
            service = GenericDatasetChatService if session and session.dataset_id else MetadataChatService
            reply = service.respond(user=request.user, conversation_id=payload.conversation_id, content=payload.message)
            yield json.dumps({"type": "delta", "content": reply}) + "\n"
            yield json.dumps({"type": "done"}) + "\n"
        except ConversationNotFoundError:
            yield json.dumps(
                {"type": "error", "message": "Conversation not found"}
            ) + "\n"
        except InvalidMessageContentError:
            yield json.dumps(
                {"type": "error", "message": "Message content cannot be empty"}
            ) + "\n"
        except (LLMConfigurationError, LLMProviderError, RuntimeError) as exc:
            yield json.dumps({"type": "error", "message": str(exc)}) + "\n"

    response = StreamingHttpResponse(
        events(),
        content_type="application/x-ndjson",
    )
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response
