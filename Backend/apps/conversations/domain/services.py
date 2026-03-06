from django.db import transaction
from django.conf import settings

from apps.conversations.models import Conversation
from apps.conversations.domain.exceptions import (
    ConversationNotFoundError,
    InvalidConversationTitleError,
)


class ConversationService:
    """
    Service layer responsible for all business logic related to Conversations.

    This service:
    - Handles ownership validation
    - Encapsulates ORM operations
    - Enforces domain invariants
    - Never returns HTTP responses
    - Raises domain-specific exceptions
    """

    @classmethod
    def create_conversation(cls, *, user, title: str, model_used: str | None = None) -> Conversation:
        """
        Create a new conversation for a given user.

        Args:
            user: Authenticated user instance.
            title (str): Title of the conversation.
            model_used (str | None): LLM model identifier.

        Returns:
            Conversation: Newly created conversation instance.

        Raises:
            InvalidConversationTitleError: If title is empty or invalid.
        """

        if not title or not title.strip():
            raise InvalidConversationTitleError("Conversation title cannot be empty.")

        model = model_used or getattr(settings, "DEFAULT_LLM_MODEL", None)

        conversation = Conversation.objects.create(
            user=user,
            title=title.strip(),
            model_used=model,
        )

        return conversation


    @classmethod
    def get_user_conversations(cls, *, user):
        """
        Retrieve all active (non-archived) conversations for a user.

        Args:
            user: Authenticated user instance.

        Returns:
            QuerySet[Conversation]: Ordered queryset of conversations.
        """

        return (
            Conversation.objects
            .filter(user=user, archived=False)
            .order_by("-last_message_at", "-created_at")
        )


    @classmethod
    def get_conversation(cls, *, user, conversation_id: int) -> Conversation:
        """
        Retrieve a single conversation ensuring ownership validation.

        Args:
            user: Authenticated user instance.
            conversation_id (int): ID of conversation.

        Returns:
            Conversation: Conversation instance.

        Raises:
            ConversationNotFoundError: If not found or not owned by user.
        """

        try:
            return Conversation.objects.get(
                id=conversation_id,
                user=user,
                archived=False,
            )
        except Conversation.DoesNotExist:
            raise ConversationNotFoundError("Conversation not found.")

   
    @classmethod
    def update_conversation(
        cls,
        *,
        user,
        conversation_id: int,
        title: str | None = None,
        archived: bool | None = None,
    ) -> Conversation:
        """
        Update conversation fields safely.

        Only allowed fields are:
        - title
        - archived

        Args:
            user: Authenticated user.
            conversation_id (int): Conversation ID.
            title (str | None): New title.
            archived (bool | None): Archive flag.

        Returns:
            Conversation: Updated conversation instance.
        """

        conversation = cls.get_conversation(user=user, conversation_id=conversation_id)

        if title is not None:
            if not title.strip():
                raise InvalidConversationTitleError("Conversation title cannot be empty.")
            conversation.title = title.strip()

        if archived is not None:
            conversation.archived = archived

        conversation.save(update_fields=["title", "archived", "updated_at"])

        return conversation


    @classmethod
    def archive_conversation(cls, *, user, conversation_id: int) -> None:
        """
        Soft-delete (archive) a conversation.

        Args:
            user: Authenticated user.
            conversation_id (int): Conversation ID.

        Raises:
            ConversationNotFoundError: If conversation does not exist.
        """

        conversation = cls.get_conversation(user=user, conversation_id=conversation_id)

        conversation.archived = True
        conversation.save(update_fields=["archived", "updated_at"])