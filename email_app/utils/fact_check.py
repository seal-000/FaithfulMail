import re
from collections import Counter


URL = re.compile(r"https?://[^\s<>\"']+|www\.[^\s<>\"']+", re.IGNORECASE)
MONTH = (
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
)
DATE = re.compile(
    rf"\b(?:{MONTH}\.?\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,\s*\d{{4}})?|"
    rf"\d{{1,2}}(?:st|nd|rd|th)?\s+{MONTH}\.?(?:\s+\d{{4}})?|"
    r"(?:(?:next|this|last)\s+)?(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday))\b",
    re.IGNORECASE,
)
NUMBER_WORDS = (
    r"(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|"
    r"thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|"
    r"billion|and)"
)
AMOUNT_WORDS = re.compile(
    rf"\b{NUMBER_WORDS}(?:[\s-]+{NUMBER_WORDS})*\s+"
    r"(?:dollars?|euros?|pounds?|cents?|USD|EUR|GBP)\b",
    re.IGNORECASE,
)
NUMBER = re.compile(
    r"(?<!\w)(?:(?:USD|EUR|GBP)\s*|[$\u00a3\u20ac]\s*)?"
    r"[+-]?\d+(?:[.,:/-]\d+)*(?:st|nd|rd|th)?"
    r"(?:\s*(?:%|dollars?|euros?|pounds?|cents?|USD|EUR|GBP|"
    r"thousand|million|billion))?(?!\w)",
    re.IGNORECASE,
)


def contains_name(text, name):
    return re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text) is not None


def _facts(text):
    urls = []

    def remove_url(match):
        url = match.group().rstrip(".,;:!?")
        while url.endswith(")") and url.count(")") > url.count("("):
            url = url[:-1]
        urls.append(url)
        return " " * len(match.group())

    remainder = URL.sub(remove_url, text)
    facts = list(urls)
    for pattern in (DATE, AMOUNT_WORDS, NUMBER):
        def remove_match(match):
            facts.append(match.group())
            return " " * len(match.group())

        remainder = pattern.sub(remove_match, remainder)
    return facts


def missing_facts(original, rewritten, names):
    missing = []
    for name in names:
        if not contains_name(rewritten, name):
            missing.append(name)

    rewritten_facts = Counter(_facts(rewritten))
    for fact in _facts(original):
        if rewritten_facts[fact]:
            rewritten_facts[fact] -= 1
        elif fact not in missing:
            missing.append(fact)
    return missing
