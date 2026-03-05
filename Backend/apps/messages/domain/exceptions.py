class MessageError(Exception):
    """Base exception for message domain errors."""
    pass


class InvalidMessageContentError(MessageError):
    """Raised when message content is empty or invalid."""
    pass