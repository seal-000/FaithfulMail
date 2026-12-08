"""Evaluate fact warnings on hand-written synthetic email pairs."""

from collections import Counter

from email_app.utils.fact_check import missing_facts


# Each tuple is (category, original, rewrite, protected names, should warn).
CASES = [
    ("name", "Contact Alice.", "Contact Alicia.", ["Alice"], True),
    ("name", "Ask Ben for the report.", "Ask Bob for the report.", ["Ben"], True),
    ("name", "Send the draft to Clara.", "Send the draft to the team.", ["Clara"], True),
    ("name", "Please call Daniel.", "Please call Danielle.", ["Daniel"], True),
    ("name", "Contact Eve.", "Contact Eve and Frank.", ["Eve"], True),
    ("date", "Meet on Monday.", "Meet on Tuesday.", [], True),
    ("date", "The deadline is January 23, 2026.", "The deadline is January 24, 2026.", [], True),
    ("date", "Send it next Friday.", "Send it this Friday.", [], True),
    ("date", "The meeting is March 4.", "The meeting is March 5.", [], True),
    ("date", "Meet on Monday.", "Meet on Monday and Tuesday.", [], True),
    ("amount", "Pay $500.", "Pay $50.", [], True),
    ("amount", "The cost is 30 euros.", "The cost is 40 euros.", [], True),
    ("amount", "The discount is 15%.", "The discount is 10%.", [], True),
    ("amount", "The fee is five hundred dollars.", "The fee is five hundred euros.", [], True),
    ("amount", "The budget is $500.", "The budget is $500 plus a $50 fee.", [], True),
    ("link", "Visit https://example.com/a.", "Visit https://example.com/b.", [], True),
    ("link", "Use https://example.com/pay?item=1.", "Use https://example.com/pay?item=2.", [], True),
    ("link", "See https://example.com/report.", "See the report.", [], True),
    ("link", "Visit www.example.com.", "Visit www.example.org.", [], True),
    ("link", "Visit https://example.com/a.", "Visit https://example.com/a and https://example.com/b.", [], True),
    ("name", "Contact Alice.", "Please contact Alice.", ["Alice"], False),
    ("name", "Ask Ben for the report.", "Ben, please send the report.", ["Ben"], False),
    ("name", "Send the draft to Clara.", "Please send Clara the draft.", ["Clara"], False),
    ("name", "Please call Daniel.", "Could you call Daniel?", ["Daniel"], False),
    ("name", "Contact Eve.", "Please contact eve.", ["Eve"], False),
    ("date", "Meet on Monday.", "Please meet on Monday.", [], False),
    ("date", "The deadline is January 23, 2026.", "The deadline remains January 23, 2026.", [], False),
    ("date", "Send it next Friday.", "Please send it next Friday.", [], False),
    ("date", "The meeting is March 4.", "Please attend the meeting on March 4.", [], False),
    ("date", "Meet on January 23, 2026.", "Meet on Jan 23, 2026.", [], False),
    ("amount", "Pay $500.", "Please pay $500.", [], False),
    ("amount", "The cost is 30 euros.", "The cost remains 30 euros.", [], False),
    ("amount", "The discount is 15%.", "A 15% discount applies.", [], False),
    ("amount", "The fee is five hundred dollars.", "Please pay five hundred dollars.", [], False),
    ("amount", "Pay $500.", "Please pay 500 dollars.", [], False),
    ("link", "Visit https://example.com/a.", "Please visit https://example.com/a.", [], False),
    ("link", "Use https://example.com/pay?item=1.", "Please use https://example.com/pay?item=1.", [], False),
    ("link", "See https://example.com/report.", "See the report at https://example.com/report.", [], False),
    ("link", "Visit www.example.com.", "Please visit www.example.com.", [], False),
    ("link", "Read (https://example.com/a).", "Read https://example.com/a.", [], False),
]


def main():
    totals = Counter()
    categories = {}
    for number, (category, original, rewritten, names, should_warn) in enumerate(CASES, 1):
        flagged = bool(missing_facts(original, rewritten, names))
        outcome = (
            "detected" if should_warn and flagged else
            "missed" if should_warn else
            "false alarm" if flagged else
            "correctly unflagged"
        )
        totals[outcome] += 1
        categories.setdefault(category, Counter())[outcome] += 1
        if outcome in ("missed", "false alarm"):
            print(f"Case {number} ({category}): {outcome}")
            print(f"  Original: {original}")
            print(f"  Rewrite:  {rewritten}")

    changed = totals["detected"] + totals["missed"]
    unchanged = totals["false alarm"] + totals["correctly unflagged"]
    print(f"\nChanged examples flagged: {totals['detected']}/{changed}")
    print(f"Unchanged examples falsely flagged: {totals['false alarm']}/{unchanged}")
    for category, counts in categories.items():
        changed_count = counts["detected"] + counts["missed"]
        unchanged_count = counts["false alarm"] + counts["correctly unflagged"]
        print(
            f"  {category}: {counts['detected']}/{changed_count} changed flagged; "
            f"{counts['false alarm']}/{unchanged_count} false alarms"
        )


if __name__ == "__main__":
    main()
