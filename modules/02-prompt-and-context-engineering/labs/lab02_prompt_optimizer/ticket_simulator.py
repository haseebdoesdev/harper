"""An offline stand-in for the two models in this lab. You do not need to edit this file.

`simulated_classifier` behaves like a small model that takes words at face value: a ticket that
mentions an error is a bug, even when the customer is asking for a refund. It gets the hard cases
right only if the *instructions* explain them, so prompt changes have real, repeatable effects.
"""

from __future__ import annotations

import json
import re

from aiprep import FakeLLM, Message

LABELS = ("billing", "bug", "account", "feature")

REFUND = r"refund|money back|credit on"
LOGIN = r"log ?in|locked out|signing in"
MISSING = r"no way to|can't"
BROKEN = r"crash|error|broken|bug|twice for every|returns nothing|wrong time|freezes|overlaps"
MONEY = r"charg|invoice|card|payment|price|bill"
WISH = r"\badd a dark|would be|support exporting|i wish|any plans"


def simulated_classifier() -> FakeLLM:
    def reply(history: list[Message]) -> str:
        prompt = history[0].content
        match = re.search(r"<ticket>(.*?)</ticket>", prompt, re.DOTALL)
        ticket = (match.group(1) if match else prompt).lower()
        rules = (prompt.replace(match.group(0), "") if match else "").lower()
        label = _classify(ticket, rules)
        if not all(name in rules for name in LABELS):
            # Nobody told it which labels exist, so it makes up its own.
            label = f"{label} issue"
        return json.dumps({"label": label})

    return FakeLLM(reply)


def _classify(ticket: str, rules: str) -> str:
    if "refund" in rules and re.search(REFUND, ticket):
        return "billing"
    if "log in" in rules and re.search(LOGIN, ticket):
        return "account"
    if "does not exist" in rules and re.search(MISSING, ticket):
        return "feature"
    for label, pattern in (("bug", BROKEN), ("billing", MONEY), ("feature", WISH)):
        if re.search(pattern, ticket):
            return label
    return "account"


LIST = "Classify the support ticket as billing, bug, account or feature."
TICKET = "<ticket>{{ticket}}</ticket>"

PROPOSALS = [
    # Names the labels: a big, easy win.
    f"{LIST}\n\n{TICKET}",
    # Loses the label list while adding a rule: worse overall.
    f"Work out what the customer wants. A refund request is about money.\n\n{TICKET}",
    # Forgets the placeholder, so the ticket would never reach the model.
    f"{LIST} A refund request is always billing.",
    f"{LIST}\nA refund request is billing, whatever caused it.\n\n{TICKET}",
    f"{LIST}\nA refund request is billing, whatever caused it.\n"
    f"Anyone who cannot log in needs account help, even if they see an error.\n"
    f"Asking for something that does not exist yet is feature, even if they call it a bug.\n\n"
    f"{TICKET}",
]


def simulated_optimizer() -> FakeLLM:
    return FakeLLM([json.dumps({"diagnosis": "...", "prompt": p}) for p in PROPOSALS])
