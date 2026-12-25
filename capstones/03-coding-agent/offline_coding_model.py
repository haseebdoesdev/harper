"""Scripts that play the part of a model on the three tasks. Provided.

They are recordings, not intelligence. They include believable mistakes: a first fix that breaks
on repeated spaces, and one that passes the visible tests but not the hidden ones.
"""

from __future__ import annotations

from aiprep import LLM, FakeLLM, ToolCall, call

Turn = str | ToolCall | list[ToolCall]

SLUGIFY: list[Turn] = [
    call("list_files"),
    [call("read_file", path="slugs.py"), call("read_file", path="test_slugs.py")],
    call("run_tests"),
    call(
        "edit_file",
        path="slugs.py",
        old='    return title.lower().replace(" ", "-")',
        new='    return re.sub(r"[^a-z0-9 ]", "", title.lower()).replace(" ", "-")',
    ),
    call("edit_file", path="slugs.py", old='titles."""\n', new='titles."""\n\nimport re\n'),
    "I removed punctuation before replacing spaces.",
    # The agent never ran the tests, and "Hello,  World!" gives a double hyphen. Our own check
    # catches it and sends the failure back.
    call(
        "edit_file",
        path="slugs.py",
        old='re.sub(r"[^a-z0-9 ]", "", title.lower()).replace(" ", "-")',
        new='re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")',
    ),
    call("run_tests"),
    "Slugs kept punctuation and repeated spaces. Each run of other characters now becomes one "
    "hyphen, and hyphens at the ends are removed. Accented letters are dropped, not converted.",
]

CART: list[Turn] = [
    call("search_code", pattern="shipping_cost|apply_discount"),
    [call("read_file", path="cart.py"), call("read_file", path="pricing.py")],
    call("run_tests"),
    call(
        "edit_file",
        path="cart.py",
        old="shipping_cost(discounted)",
        new="shipping_cost(self.subtotal())",
    ),
    call("run_tests"),
    # Tests are green, but the task also said how to round. The hidden tests check that.
    "Free shipping was judged on the discounted amount, so a discount could add a shipping fee. "
    "It now uses the subtotal before the discount.",
]

INTERVALS: list[Turn] = [
    [call("read_file", path="intervals.py"), call("read_file", path="test_intervals.py")],
    call("run_tests"),
    call(
        "edit_file",
        path="intervals.py",
        old="(merged[-1][0], end)",
        new="(merged[-1][0], max(merged[-1][1], end))",
    ),
    call(
        "edit_file",
        path="intervals.py",
        old="            merged.append((start, end))\n    return merged\n",
        new="""            merged.append((start, end))
    return merged


def free_slots(busy: list[Interval], day_start: int, day_end: int) -> list[Interval]:
    \"\"\"The gaps between busy intervals within the day.\"\"\"
    slots: list[Interval] = []
    free_from = day_start
    for start, end in merge(busy):
        if start > free_from:
            slots.append((free_from, min(start, day_end)))
        free_from = max(free_from, end)
        if free_from >= day_end:
            return slots
    return [*slots, (free_from, day_end)]
""",
    ),
    call("run_tests"),
    "merge shortened an interval that contained another one. I fixed that and added free_slots.",
]

SCRIPTS = {"slugs.py": SLUGIFY, "cart.py": CART, "intervals.py": INTERVALS}


def offline_model_for(files: list[str]) -> LLM:
    """The recording for the repository that contains these files."""
    script = next(s for name, s in SCRIPTS.items() if name in files)
    return FakeLLM(list(script))
