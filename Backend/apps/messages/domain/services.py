from django.db import transaction
from django.db.models import Max

from apps.messages.models import Message
from apps.messages.domain.exceptions import (
    InvalidMessageContentError,
    LLMConfigurationError,
    LLMProviderError,
)
from apps.conversations.domain.services import ConversationService
from openai import APIError, OpenAI
from django.conf import settings
from django.utils import timezone


# =========================================================
# MessageService
# =========================================================

class MessageService:
    """
    Service layer responsible for all business logic related to Messages.

    This service:
    - Handles safe sequence ordering
    - Encapsulates ORM access
    - Enforces message invariants
    - Is transaction-safe
    - Never returns HTTP responses
    """

    @classmethod
    def create_message(
        cls,
        *,
        conversation,
        role: str,
        content: str,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        total_tokens: int | None = None,
    ) -> Message:
        """
        Create a new message in a conversation using transaction-safe sequencing.
        """

        if not content or not content.strip():
            raise InvalidMessageContentError("Message content cannot be empty.")

        with transaction.atomic():

            last_sequence = (
                Message.objects
                .select_for_update()
                .filter(conversation=conversation)
                .aggregate(max_seq=Max("sequence_number"))
            )["max_seq"]

            next_sequence = (last_sequence or 0) + 1

            message = Message.objects.create(
                conversation=conversation,
                role=role,
                content=content.strip(),
                sequence_number=next_sequence,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=total_tokens,
            )

        return message

    # -----------------------------------------------------

    @classmethod
    def get_conversation_messages(cls, *, conversation):
        """
        Retrieve all messages for a conversation in correct order.
        """

        return (
            Message.objects
            .filter(conversation=conversation)
            .order_by("sequence_number")
        )

    # -----------------------------------------------------

    @classmethod
    def get_conversation_messages_paginated(
        cls,
        *,
        conversation,
        limit: int = 30,
        offset: int = 0,
    ):
        """
        Retrieve paginated messages for chat history scrolling.
        """

        qs = (
            Message.objects
            .filter(conversation=conversation)
            .order_by("-sequence_number")
        )

        total = qs.count()

        messages = list(qs[offset:offset + limit])

        has_more = total > offset + limit

        return {
            "messages": messages,
            "has_more": has_more,
        }

    @classmethod
    def build_llm_payload(cls, *, conversation) -> list[dict]:
        """
        Build LLM-compatible payload from conversation messages.
        """

        messages = cls.get_conversation_messages(conversation=conversation)

        return [
            {
                "role": message.role,
                "content": message.content,
            }
            for message in messages
        ]


# =========================================================
# ChatService (Orchestration Layer)
# =========================================================

class ChatService:
    """
    Orchestration layer for chat interactions.

    Responsible for:
    - Validating conversation ownership
    - Creating user message
    - Building LLM payload
    - Calling the configured LLM provider
    - Creating assistant message
    """

    @classmethod
    def send_message(
        cls,
        *,
        user,
        conversation_id: int,
        content: str,
    ) -> dict:
        """
        Process a user message and generate assistant reply.
        """

        # 1️⃣ Validate conversation ownership
        conversation = ConversationService.get_conversation(
            user=user,
            conversation_id=conversation_id,
        )

        # 2️⃣ Create user message
        user_message = MessageService.create_message(
            conversation=conversation,
            role="user",
            content=content,
        )

        if conversation.title in {"New Chat", "New Conversation", ""}:
            conversation.title = content[:60]  # keep title short
            conversation.save(update_fields=["title"])

        # 3️⃣ Build LLM payload
        payload = MessageService.build_llm_payload(
            conversation=conversation
        )

        # 4️⃣ Call LLM
        assistant_reply, token_data = cls._call_llm(payload)

        # 5️⃣ Create assistant message
        assistant_message = MessageService.create_message(
            conversation=conversation,
            role="assistant",
            content=assistant_reply,
            input_tokens=token_data.get("input_tokens"),
            output_tokens=token_data.get("output_tokens"),
            total_tokens=token_data.get("total_tokens"),
        )

        conversation.last_message_at = timezone.now()
        conversation.save(update_fields=["last_message_at"])
        
        return {
            "conversation": conversation,
            "user_message": user_message,
            "assistant_message": assistant_message,
        }

    # -----------------------------------------------------
    @classmethod
    def _client(cls) -> OpenAI:
        api_key = (settings.OPENAI_API_KEY or "").strip()
        if not api_key or api_key == "replace_this":
            raise LLMConfigurationError(
                "OpenAI is not configured. Add a valid OPENAI_API_KEY."
            )
        return OpenAI(api_key=api_key)

    @classmethod
    def _call_llm(cls, payload: list[dict]) -> tuple[str, dict]:
        """
        Calls OpenAI Chat Completion API.

        Args:
            payload (list[dict]): Conversation history formatted for LLM.

        Returns:
            tuple:
                - assistant_reply (str)
                - token_data (dict)
        """

        try:
            response = cls._client().chat.completions.create(
                model=settings.OPENAI_MODEL,
                messages=payload,
            )
        except LLMConfigurationError:
            raise
        except APIError as exc:
            raise LLMProviderError(
                "The AI provider could not complete the request. Try again."
            ) from exc

        assistant_reply = response.choices[0].message.content

        usage = response.usage

        token_data = {
            "input_tokens": usage.prompt_tokens,
            "output_tokens": usage.completion_tokens,
            "total_tokens": usage.total_tokens,
        }

        return assistant_reply, token_data

    @classmethod
    def stream_message(cls, *, user, conversation_id: int, content: str):
        """Yield text deltas and persist the complete assistant response."""
        conversation = ConversationService.get_conversation(
            user=user,
            conversation_id=conversation_id,
        )
        MessageService.create_message(
            conversation=conversation,
            role="user",
            content=content,
        )
        if conversation.title in {"New Chat", "New Conversation", ""}:
            conversation.title = content[:60]
            conversation.save(update_fields=["title"])

        payload = MessageService.build_llm_payload(conversation=conversation)
        chunks: list[str] = []
        try:
            stream = cls._client().chat.completions.create(
                model=settings.OPENAI_MODEL,
                messages=payload,
                stream=True,
            )
            for event in stream:
                delta = event.choices[0].delta.content or ""
                if delta:
                    chunks.append(delta)
                    yield delta
        except LLMConfigurationError:
            raise
        except APIError as exc:
            raise LLMProviderError(
                "The AI provider could not complete the request. Try again."
            ) from exc

        assistant_reply = "".join(chunks).strip()
        if assistant_reply:
            MessageService.create_message(
                conversation=conversation,
                role="assistant",
                content=assistant_reply,
            )
            conversation.last_message_at = timezone.now()
            conversation.save(update_fields=["last_message_at"])
