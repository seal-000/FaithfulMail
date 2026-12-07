import re
import time

from django.conf import settings
from google import genai
from google.genai import _interactions_errors
from google.genai._gaos.utils import eventstreaming


class RephraseError(Exception):
    pass


class RetryableRephraseError(RephraseError):
    pass


MODELS = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")
TONE_INSTRUCTIONS = {
    "professional": "",
    "friendly": "Use a warm, friendly tone while remaining appropriate for an email.",
    "formal": "Use a formal, respectful tone.",
    "concise": "Use a concise, direct tone without omitting relevant details.",
}
SYSTEM_INSTRUCTION = (
    "Rewrite the user's text as exactly one professional email in plain text. "
    "Return only the email, without explanations, options, or Markdown. "
    "Preserve names, dates, times, amounts, and links exactly as written. "
    "Do not invent or infer details, including dates, AM or PM, identities, "
    "or relationships. Leave ambiguity unresolved. Avoid introducing the "
    "sender by name in the body if the email is signed with that name."
)


def remove_redundant_sender_introduction(text):
    signature = re.search(
        r"(?im)^(?:best regards|kind regards|regards|sincerely|best|thanks|thank you)"
        r"[ \t]*,?[ \t]*\r?\n[ \t]*([^\r\n]+?)[ \t]*$",
        text,
    )
    if not signature:
        return text

    name = signature.group(1).strip()
    introduction = re.compile(
        r"(?im)^[ \t]*(?:this is|my name is|i'm|i am)[ \t]+"
        + re.escape(name)
        + r"\.[ \t]*"
    )
    return introduction.sub("", text, count=1)


def stream_rephrase(text, tone="professional"):
    tone_instruction = TONE_INSTRUCTIONS[tone]
    if not settings.GEMINI_API_KEY:
        raise RephraseError("GEMINI_API_KEY is not configured.")

    last_error = None
    with genai.Client(api_key=settings.GEMINI_API_KEY) as client:
        for attempt in range(len(MODELS) * 2):
            if attempt:
                yield {"type": "reset"}
                time.sleep(min(2 ** (attempt - 1), 4))
            try:
                parts = []
                completed = False
                with client.interactions.create(
                    model=MODELS[attempt // 2],
                    system_instruction=SYSTEM_INSTRUCTION + (" " + tone_instruction if tone_instruction else ""),
                    input=text,
                    store=False,
                    timeout=60,
                    stream=True,
                ) as events:
                    for event in events:
                        if event.event_type == "step.delta" and event.delta.type == "text":
                            if not isinstance(event.delta.text, str):
                                raise RephraseError("Gemini returned invalid text.")
                            parts.append(event.delta.text)
                            yield {"type": "chunk", "text": event.delta.text}
                        elif event.event_type == "interaction.completed":
                            interaction = getattr(event, "interaction", None)
                            if isinstance(interaction, dict):
                                completed = interaction.get("status") == "completed"
                            else:
                                completed = getattr(interaction, "status", None) == "completed"
                        elif event.event_type == "error":
                            code = str(event.error.code).lower()
                            if code in {"429", "500", "502", "503", "504", "gateway_timeout",
                                        "unavailable", "resource_exhausted", "internal"}:
                                raise RetryableRephraseError("Gemini reported a temporary error.")
                            raise RephraseError("Gemini reported an error.")
                content = "".join(parts)
                if not completed or not content.strip():
                    raise RetryableRephraseError("Gemini returned an incomplete response.")
                yield {"type": "complete", "text": remove_redundant_sender_introduction(content)}
                return
            except (_interactions_errors.APIError, eventstreaming.httpx.TransportError,
                    RetryableRephraseError) as exc:
                if isinstance(exc, _interactions_errors.APIError):
                    status = getattr(exc, "status_code", None)
                    if isinstance(status, int):
                        if status != 429 and not 500 <= status < 600:
                            raise RephraseError("Gemini could not generate an email.") from exc
                    elif not isinstance(exc, _interactions_errors.APIConnectionError):
                        raise RephraseError("Gemini could not generate an email.") from exc
                last_error = exc
            except ValueError as exc:
                raise RephraseError("Gemini returned an invalid response.") from exc
    raise RephraseError("Gemini could not generate an email after retries.") from last_error


def rephrase_text(text: str, tone="professional"):
    for event in stream_rephrase(text, tone):
        if event["type"] == "complete":
            return event["text"]
    raise RephraseError("Gemini did not complete the rewrite.")
