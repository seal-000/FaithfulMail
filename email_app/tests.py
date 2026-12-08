import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

from django.db import DatabaseError
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from google.genai import _interactions_errors
from google.genai._gaos.google_genai import _parse_server_event

from .forms import RephraseForm
from .utils.fact_check import missing_facts
from .models import RephrasedText
from .utils.gemini import RephraseError, rephrase_text, remove_redundant_sender_introduction, stream_rephrase
from .utils.rate_limit import consume_rewrite
from .views import index, rewrite_stream


def _stream_events(*events):
    stream = MagicMock()
    stream.__enter__.return_value = iter(events)
    return stream


def _text_event(text):
    return SimpleNamespace(event_type="step.delta", delta=SimpleNamespace(type="text", text=text))


def _complete_event():
    return SimpleNamespace(event_type="interaction.completed", interaction=SimpleNamespace(status="completed"))


class PageDesignTests(SimpleTestCase):
    @override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver"])
    def test_missing_page_shows_custom_404_with_home_link(self):
        response = self.client.get("/page-that-does-not-exist")
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")
        self.assertContains(response, "This page got lost.", status_code=404)
        self.assertContains(response, 'href="/"', status_code=404)

    def test_spheres_only_appear_when_signed_out(self):
        request = RequestFactory().get("/")
        request.session = {}
        response = index(request)
        self.assertContains(response, 'id="sphere-canvas"')
        self.assertContains(response, 'class="scene-fallback"')
        self.assertContains(response, 'href="/login"')
        self.assertContains(response, 'href="https://github.com/seal-000/faithful-mail"')
        self.assertContains(response, 'aria-label="View FaithfulMail on GitHub"')
        self.assertContains(response, 'title="View project on GitHub"')

        request.session = {"user": {"userinfo": {"name": "Test", "sub": "test"}}}
        response = index(request)
        self.assertNotContains(response, 'id="sphere-canvas"')
        self.assertNotContains(response, 'href="https://github.com/seal-000/faithful-mail"')
        self.assertContains(response, 'id="rephrase-form"')
        self.assertContains(response, 'id="result-placeholder"')


class ToneChoiceTests(SimpleTestCase):
    def test_tone_buttons_default_to_professional_and_keep_selection_on_error(self):
        request = RequestFactory().get("/")
        request.session = {"user": {"userinfo": {"name": "Test", "sub": "test"}}}
        response = index(request)
        self.assertRegex(response.content.decode(), r'name="tone" value="professional"[^>]*checked')
        self.assertContains(response, "Friendly")
        self.assertContains(response, "Formal")
        self.assertContains(response, "Concise")

        request = RequestFactory().post("/", {"text_to_rephrase": "", "tone": "friendly"})
        request.session = {"user": {"userinfo": {"name": "Test", "sub": "test"}}}
        response = index(request)
        self.assertRegex(response.content.decode(), r'name="tone" value="friendly"[^>]*checked')

    def test_tone_defaults_for_older_submissions_and_rejects_unknown_values(self):
        form = RephraseForm({"text_to_rephrase": "hello"})
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["tone"], "professional")
        form = RephraseForm({"text_to_rephrase": "hello", "tone": "unknown"})
        self.assertFalse(form.is_valid())
        self.assertIn("tone", form.errors)

    @patch("email_app.views.consume_rewrite", return_value=True)
    @patch("email_app.views.rephrase_text", return_value="Hello.")
    def test_standard_rewrite_receives_selected_tone(self, rephrase, consume):
        request = RequestFactory().post("/", {"text_to_rephrase": "hello", "tone": "formal"})
        request.session = {"user": {"userinfo": {"sub": "test"}}}
        self.assertContains(index(request), "Hello.")
        rephrase.assert_called_once_with("hello", "formal")

    @patch("email_app.views.consume_rewrite", return_value=True)
    @patch("email_app.views.stream_rephrase")
    def test_stream_receives_selected_tone_and_rejects_invalid_tone(self, stream, consume):
        stream.return_value = iter([{"type": "complete", "text": "Hello."}])
        request = RequestFactory().post("/rewrite/stream", {"text_to_rephrase": "hello", "tone": "friendly"})
        request.session = {"user": {"userinfo": {"sub": "test"}}}
        response = rewrite_stream(request)
        list(response.streaming_content)
        stream.assert_called_once_with("hello", "friendly")

        consume.reset_mock()
        stream.reset_mock()
        request = RequestFactory().post("/rewrite/stream", {"text_to_rephrase": "hello", "tone": "unknown"})
        request.session = {"user": {"userinfo": {"sub": "test"}}}
        self.assertEqual(rewrite_stream(request).status_code, 400)
        consume.assert_not_called()
        stream.assert_not_called()


@override_settings(GEMINI_API_KEY="test-token")
class RephraseTests(SimpleTestCase):
    @patch("email_app.utils.gemini.genai.Client")
    def test_selected_tone_is_in_system_instruction(self, client_class):
        create = client_class.return_value.__enter__.return_value.interactions.create
        for tone, instruction in (
            ("friendly", "warm, friendly tone"),
            ("formal", "formal, respectful tone"),
            ("concise", "concise, direct tone"),
        ):
            with self.subTest(tone=tone):
                create.return_value = _stream_events(_text_event("Hello"), _complete_event())
                self.assertEqual(rephrase_text("hello", tone), "Hello")
                self.assertIn(instruction, create.call_args.kwargs["system_instruction"])
                self.assertIn("Preserve names, dates, times, amounts, and links", create.call_args.kwargs["system_instruction"])

    @patch("email_app.utils.gemini.genai.Client")
    def test_interaction_response(self, client_class):
        client = client_class.return_value.__enter__.return_value
        delta = _parse_server_event({"event_type": "step.delta", "index": 1,
                                     "delta": {"type": "text", "text": "Dear team"}})
        completion = _parse_server_event({"event_type": "interaction.completed",
                                          "interaction": {"id": "test", "status": "completed", "object": "interaction"}})
        client.interactions.create.return_value = _stream_events(delta, completion)

        self.assertEqual(rephrase_text("hello"), "Dear team")
        client_class.assert_called_once_with(api_key="test-token")
        kwargs = client.interactions.create.call_args.kwargs
        self.assertEqual(kwargs["input"], "hello")
        self.assertIn("exactly one professional email", kwargs["system_instruction"])
        self.assertIn("Do not invent or infer details", kwargs["system_instruction"])
        self.assertIn("AM or PM", kwargs["system_instruction"])
        self.assertFalse(kwargs["store"])
        self.assertTrue(kwargs["stream"])

    @patch("email_app.utils.gemini.time.sleep")
    @patch("email_app.utils.gemini.genai.Client")
    def test_connection_and_invalid_responses_raise_error(self, client_class, sleep):
        create = client_class.return_value.__enter__.return_value.interactions.create
        create.side_effect = _interactions_errors.APIConnectionError(request=Mock())
        with self.assertRaises(RephraseError):
            rephrase_text("hello")

        create.side_effect = None
        create.return_value = _stream_events(_complete_event())
        with self.assertRaises(RephraseError):
            rephrase_text("hello")

    @patch("email_app.utils.gemini.time.sleep")
    @patch("email_app.utils.gemini.genai.Client")
    def test_retries_then_falls_back_and_discards_partial_output(self, client_class, sleep):
        create = client_class.return_value.__enter__.return_value.interactions.create

        def partial():
            yield _text_event("Incomplete")
            raise _interactions_errors.APIConnectionError(request=Mock())

        broken = MagicMock()
        broken.__enter__.return_value = partial()
        create.side_effect = [
            broken,
            _interactions_errors.APIConnectionError(request=Mock()),
            _stream_events(_text_event("Final"), _complete_event()),
        ]
        events = list(stream_rephrase("hello"))
        self.assertEqual(events, [
            {"type": "chunk", "text": "Incomplete"},
            {"type": "reset"},
            {"type": "reset"},
            {"type": "chunk", "text": "Final"},
            {"type": "complete", "text": "Final"},
        ])
        self.assertEqual([call.kwargs["model"] for call in create.call_args_list],
                         ["gemini-3.5-flash-lite", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"])

    @patch("email_app.utils.gemini.time.sleep")
    @patch("email_app.utils.gemini.genai.Client")
    def test_authentication_error_does_not_retry(self, client_class, sleep):
        create = client_class.return_value.__enter__.return_value.interactions.create
        response = Mock(status_code=401)
        create.side_effect = _interactions_errors.APIStatusError("unauthorized", response=response, body=None)
        with self.assertRaises(RephraseError):
            rephrase_text("hello")
        self.assertEqual(create.call_count, 1)
        sleep.assert_not_called()

    @patch("email_app.utils.gemini.time.sleep")
    @patch("email_app.utils.gemini.genai.Client")
    def test_retries_http_503(self, client_class, sleep):
        create = client_class.return_value.__enter__.return_value.interactions.create
        response = Mock(status_code=503)
        create.side_effect = [
            _interactions_errors.APIStatusError("unavailable", response=response, body=None),
            _stream_events(_text_event("Recovered"), _complete_event()),
        ]
        self.assertEqual(rephrase_text("hello"), "Recovered")
        self.assertEqual(create.call_count, 2)

    @override_settings(GEMINI_API_KEY=None)
    @patch("email_app.utils.gemini.genai.Client")
    def test_missing_key_fails_without_request(self, client_class):
        with self.assertRaisesRegex(RephraseError, "GEMINI_API_KEY"):
            rephrase_text("hello")
        client_class.assert_not_called()

    def test_removes_introduction_matching_signature(self):
        text = "Hi Julia,\n\nThis is Maria. I am writing to confirm.\n\nBest regards,\nMaria"
        self.assertEqual(
            remove_redundant_sender_introduction(text),
            "Hi Julia,\n\nI am writing to confirm.\n\nBest regards,\nMaria",
        )

    @patch("email_app.utils.gemini.genai.Client")
    def test_rewrite_removes_redundant_introduction(self, client_class):
        client = client_class.return_value.__enter__.return_value
        client.interactions.create.return_value = _stream_events(
            _text_event("Hi Julia,\n\nThis is Maria. Please confirm.\n\nBest regards,\nMaria"),
            _complete_event(),
        )
        self.assertEqual(
            rephrase_text("Maria to Julia: Please confirm."),
            "Hi Julia,\n\nPlease confirm.\n\nBest regards,\nMaria",
        )

    def test_retains_introduction_with_different_or_missing_signature(self):
        for text in ("This is Maria.\n\nBest regards,\nJulia", "This is Maria. Please reply."):
            self.assertEqual(remove_redundant_sender_introduction(text), text)

    @patch("email_app.views.consume_rewrite", return_value=True)
    @patch("email_app.views.RephrasedText.objects.create")
    @patch("email_app.views.rephrase_text", side_effect=RephraseError("unavailable"))
    def test_failure_is_shown_without_saving_history(self, rephrase, create, consume):
        request = RequestFactory().post("/", {"text_to_rephrase": "hello"})
        request.session = {"user": {"userinfo": {"sub": "auth0|test", "email": "test@example.com"}}}

        with self.assertLogs("email_app.views", level="ERROR"):
            response = index(request)

        self.assertContains(response, "Could not rephrase your email.")
        self.assertContains(response, "hello")
        create.assert_not_called()

    @patch("email_app.views.rephrase_text")
    @patch("email_app.views.consume_rewrite", return_value=False)
    def test_non_streaming_request_respects_limit(self, consume, rephrase):
        request = RequestFactory().post("/", {"text_to_rephrase": "hello"})
        request.session = {"user": {"userinfo": {"sub": "auth0|test", "email": "test@example.com"}}}
        response = index(request)
        self.assertContains(response, "100 rewrites per UTC day")
        rephrase.assert_not_called()

    @patch("email_app.views.rephrase_text")
    @patch("email_app.views.consume_rewrite", side_effect=DatabaseError("unavailable"))
    def test_non_streaming_database_failure_is_reported(self, consume, rephrase):
        request = RequestFactory().post("/", {"text_to_rephrase": "hello"})
        request.session = {"user": {"userinfo": {"sub": "auth0|test", "email": "test@example.com"}}}
        with self.assertLogs("email_app.views", level="ERROR"):
            response = index(request)
        self.assertContains(response, "Could not check the rewrite limit or save the email")
        rephrase.assert_not_called()


class FactPreservationTests(SimpleTestCase):
    def test_detects_changed_names_dates_amounts_and_links(self):
        original = "Ask Alice about $500 on January 23, 2026: https://example.com/a?x=1."
        rewritten = "Ask Alison about $50 on January 24, 2026: https://example.com/a?x=2."

        self.assertEqual(
            missing_facts(original, rewritten, ["Alice"]),
            ["Alice", "https://example.com/a?x=1", "January 23, 2026", "$500"],
        )

    def test_preserved_facts_and_link_punctuation(self):
        original = "Tell Alice: $500 is due on 2026-03-04 (https://example.com/pay)."
        rewritten = "Alice, please pay $500 by 2026-03-04: https://example.com/pay."

        self.assertEqual(missing_facts(original, rewritten, ["Alice"]), [])

    def test_repeated_facts_and_written_amounts(self):
        self.assertEqual(
            missing_facts("Pay five hundred dollars next Monday; then $10 and $10.",
                          "Pay five hundred euros next Tuesday; then $10.", []),
            ["next Monday", "five hundred dollars", "$10"],
        )

    def test_names_must_exist_in_original(self):
        form = RephraseForm({"text_to_rephrase": "Contact Joanne.", "protected_names": "Ann"})
        self.assertFalse(form.is_valid())
        self.assertIn("protected_names", form.errors)

    @patch("email_app.views.consume_rewrite", return_value=True)
    @patch("email_app.views.RephrasedText.objects.create")
    @patch("email_app.views.rephrase_text", return_value="Send Alison $50.")
    def test_flagged_rewrite_is_shown_but_not_saved(self, rephrase, create, consume):
        request = RequestFactory().post("/", {
            "text_to_rephrase": "Send Alice $500.",
            "protected_names": "Alice",
        })
        request.session = {"user": {"userinfo": {"sub": "auth0|test", "email": "test@example.com"}}}

        response = index(request)

        self.assertContains(response, "not saved to history")
        self.assertContains(response, "Alice")
        self.assertContains(response, "$500")
        self.assertContains(response, "Send Alison $50.")
        create.assert_not_called()

    @patch("email_app.views.consume_rewrite", return_value=True)
    @patch("email_app.views.RephrasedText.objects.create")
    @patch("email_app.views.rephrase_text", return_value="Alice, please send $500.")
    def test_preserved_rewrite_is_saved(self, rephrase, create, consume):
        request = RequestFactory().post("/", {
            "text_to_rephrase": "Alice send $500.",
            "protected_names": "Alice",
        })
        request.session = {"user": {"userinfo": {"sub": "auth0|test", "email": "test@example.com"}}}

        response = index(request)

        self.assertRegex(response.content.decode(), r'<div id="fact-warning"[^>]*\shidden(?:\s|>)')
        create.assert_called_once_with(
            user_email="test@example.com",
            original_text="Alice send $500.",
            rephrased_text="Alice, please send $500.",
        )

    @patch("email_app.views.consume_rewrite", return_value=True)
    @patch("email_app.views.RephrasedText.objects.create")
    @patch("email_app.views.rephrase_text", return_value="Hello,\n\nPlease see <details>.")
    def test_rewrite_keeps_line_breaks_and_escapes_html(self, rephrase, create, consume):
        request = RequestFactory().post("/", {"text_to_rephrase": "hello"})
        request.session = {"user": {"userinfo": {"sub": "auth0|test", "email": "test@example.com"}}}

        response = index(request)

        self.assertContains(response, "Hello,\n\nPlease see &lt;details&gt;.")


class RateLimitAndStreamTests(TestCase):
    def test_daily_limit_is_per_user_and_resets_at_midnight_utc(self):
        with patch("email_app.utils.rate_limit.timezone.now",
                   return_value=datetime(2026, 12, 7, 23, 59, tzinfo=timezone.utc)):
            self.assertTrue(all(consume_rewrite("user-a") for _ in range(100)))
            self.assertFalse(consume_rewrite("user-a"))
            self.assertTrue(consume_rewrite("user-b"))
        with patch("email_app.utils.rate_limit.timezone.now",
                   return_value=datetime(2026, 12, 8, 0, 0, tzinfo=timezone.utc)):
            self.assertTrue(consume_rewrite("user-a"))

    @patch("email_app.views.stream_rephrase")
    def test_stream_shows_preview_and_checks_before_saving(self, stream):
        stream.return_value = iter([
            {"type": "chunk", "text": "Send Alison $50."},
            {"type": "complete", "text": "Send Alison $50."},
        ])
        request = RequestFactory().post("/rewrite/stream", {
            "text_to_rephrase": "Send Alice $500.", "protected_names": "Alice",
        })
        request.session = {"user": {"userinfo": {"sub": "auth0|a", "email": "a@example.com"}}}
        response = rewrite_stream(request)
        messages = [json.loads(line) for line in b"".join(response.streaming_content).splitlines()]
        self.assertEqual(messages[1]["type"], "chunk")
        self.assertEqual(messages[-1]["changed_facts"], ["Alice", "$500"])
        self.assertFalse(RephrasedText.objects.exists())

    @patch("email_app.views.stream_rephrase")
    def test_completed_stream_saves_only_checked_result(self, stream):
        stream.return_value = iter([
            {"type": "chunk", "text": "Alice"},
            {"type": "complete", "text": "Alice, please send $500."},
        ])
        request = RequestFactory().post("/rewrite/stream", {
            "text_to_rephrase": "Alice send $500.", "protected_names": "Alice",
        })
        request.session = {"user": {"userinfo": {"sub": "auth0|a", "email": "a@example.com"}}}
        response = rewrite_stream(request)
        messages = [json.loads(line) for line in b"".join(response.streaming_content).splitlines()]
        self.assertEqual(messages[-1]["changed_facts"], [])
        self.assertEqual(RephrasedText.objects.get().rephrased_text, "Alice, please send $500.")

    @patch("email_app.views.stream_rephrase")
    def test_failed_stream_is_not_saved(self, stream):
        def events():
            yield {"type": "chunk", "text": "partial"}
            raise RephraseError("unavailable")

        stream.return_value = events()
        request = RequestFactory().post("/rewrite/stream", {"text_to_rephrase": "hello"})
        request.session = {"user": {"userinfo": {"sub": "auth0|a", "email": "a@example.com"}}}
        with self.assertLogs("email_app.views", level="ERROR"):
            response = rewrite_stream(request)
            messages = [json.loads(line) for line in b"".join(response.streaming_content).splitlines()]
        self.assertEqual(messages[-1]["type"], "error")
        self.assertFalse(RephrasedText.objects.exists())

    @patch("email_app.views.stream_rephrase")
    def test_unauthenticated_and_over_limit_requests_are_rejected(self, stream):
        request = RequestFactory().post("/rewrite/stream", {"text_to_rephrase": "hello"})
        request.session = {}
        self.assertEqual(rewrite_stream(request).status_code, 401)
        request.session = {"user": {"userinfo": {"sub": "auth0|a", "email": "a@example.com"}}}
        for _ in range(100):
            self.assertTrue(consume_rewrite("auth0|a"))
        self.assertEqual(rewrite_stream(request).status_code, 429)
        stream.assert_not_called()
