class MessageError(Exception):
    """Base exception for message domain errors."""
    pass


class InvalidMessageContentError(MessageError):
    """Raised when message content is empty or invalid."""
    pass


class LLMConfigurationError(MessageError):
    """Raised when the language-model provider is not configured."""
    pass


class LLMProviderError(MessageError):
    """Raised when the language-model provider cannot complete a request."""
    pass
