from unittest.mock import patch

from django.test import TestCase, override_settings

from apps.conversations.models import Conversation
from apps.messages.domain.exceptions import (
    InvalidMessageContentError,
    LLMConfigurationError,
)
from apps.messages.domain.services import ChatService, MessageService
from apps.messages.models import Message
from apps.users.models import User


class MessageServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="tester",
            email="tester@example.com",
            password="password-for-tests",
        )
        self.conversation = Conversation.objects.create(
            user=self.user,
            title="New Chat",
        )

    def test_messages_receive_sequential_numbers(self):
        first = MessageService.create_message(
            conversation=self.conversation,
            role=Message.Role.USER,
            content="Hello",
        )
        second = MessageService.create_message(
            conversation=self.conversation,
            role=Message.Role.ASSISTANT,
            content="Hi",
        )

        self.assertEqual((first.sequence_number, second.sequence_number), (1, 2))

    def test_empty_message_is_rejected(self):
        with self.assertRaises(InvalidMessageContentError):
            MessageService.create_message(
                conversation=self.conversation,
                role=Message.Role.USER,
                content="   ",
            )

    @patch.object(
        ChatService,
        "_call_llm",
        return_value=("A useful response", {"total_tokens": 7}),
    )
    def test_chat_persists_both_messages_and_updates_title(self, _call_llm):
        result = ChatService.send_message(
            user=self.user,
            conversation_id=self.conversation.id,
            content="Explain this project",
        )

        self.conversation.refresh_from_db()
        self.assertEqual(self.conversation.title, "Explain this project")
        self.assertIsNotNone(self.conversation.last_message_at)
        self.assertEqual(self.conversation.messages.count(), 2)
        self.assertEqual(result["assistant_message"].content, "A useful response")

    @override_settings(OPENAI_API_KEY="")
    def test_missing_openai_key_has_clear_error(self):
        with self.assertRaisesRegex(
            LLMConfigurationError, "OPENAI_API_KEY"
        ):
            ChatService._client()
