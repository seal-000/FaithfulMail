import requests
from django.conf import settings


class RephraseError(Exception):
    pass


def rephrase_text(text: str):
    url = "https://router.huggingface.co/v1/chat/completions"
    headers = {"Authorization": f"Bearer {settings.HUGGING_FACE_API_KEY}"}
    payload = {
        "model": "deepseek-ai/DeepSeek-V4.1-Flash",
        "messages": [
            {"role": "user", "content": f"Convert this to a professional email: {text}"}
        ],
        "temperature": 0.5,
        "max_tokens": 1024,
        "top_p": 0.95,
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=60)
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise ValueError("The inference response did not contain generated text.")
        return content
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as exc:
        raise RephraseError("Hugging Face could not generate an email.") from exc
