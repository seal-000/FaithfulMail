from unittest.mock import Mock, patch

import requests
from django.test import RequestFactory, SimpleTestCase, override_settings

from .utils.huggingface import RephraseError, rephrase_text
from .views import index


@override_settings(HUGGING_FACE_API_KEY="test-token")
class RephraseTests(SimpleTestCase):
    @patch("email_app.utils.huggingface.requests.post")
    def test_chat_completion_response(self, post):
        response = Mock()
        response.json.return_value = {"choices": [{"message": {"content": "Dear team"}}]}
        post.return_value = response

        self.assertEqual(rephrase_text("hello"), "Dear team")
        self.assertEqual(post.call_args.kwargs["json"]["messages"][0]["content"],
                         "Convert this to a professional email: hello")
        self.assertEqual(post.call_args.args[0],
                         "https://router.huggingface.co/v1/chat/completions")

    @patch("email_app.utils.huggingface.requests.post")
    def test_connection_and_invalid_responses_raise_error(self, post):
        post.side_effect = requests.ConnectionError("unavailable")
        with self.assertRaises(RephraseError):
            rephrase_text("hello")

        post.side_effect = None
        post.return_value.json.return_value = {"choices": []}
        with self.assertRaises(RephraseError):
            rephrase_text("hello")

    @patch("email_app.views.RephrasedText.objects.create")
    @patch("email_app.views.rephrase_text", side_effect=RephraseError("unavailable"))
    def test_failure_is_shown_without_saving_history(self, rephrase, create):
        request = RequestFactory().post("/", {"text_to_rephrase": "hello"})
        request.session = {"user": {"userinfo": {"email": "test@example.com"}}}

        with self.assertLogs("email_app.views", level="ERROR"):
            response = index(request)

        self.assertContains(response, "Could not rephrase your email.")
        self.assertContains(response, "hello")
        create.assert_not_called()
