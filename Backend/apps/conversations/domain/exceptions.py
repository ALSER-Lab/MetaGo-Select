class ConversationError(Exception):
    """Base exception for conversation domain errors."""
    pass


class ConversationNotFoundError(ConversationError):
    """Raised when a conversation does not exist or does not belong to the user."""
    pass


class InvalidConversationTitleError(ConversationError):
    """Raised when the conversation title is invalid."""
    pass